"""Post-study audit of teacher transactions in the pinned MemRSI executor.

Use the fit-only export. No policy, benchmark, reader or promotion rule changes.
The original retriever's displayed lists are inputs. The executor receives their
local-to-bank index maps, never a guessed global index. Only counts are exported.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import replace
from itertools import groupby
from statistics import mean

import numpy as np

from .contract import FIT, clock, elapsed
from .freeze import RESULTS, verify
from .learn import credit_module, route
from .population import SPEAKERS, UPSTREAM, episodes
from .prepare import save, verify_tree


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def related(prefix, bank):
    """Parse the complete displayed section. Fail closed on a missing or malformed block."""
    _, marker, body = prefix.rpartition("Existing memories:\n")
    require(marker, "missing display section")
    body = body.strip()
    if body == "None":
        return []
    blocks = body.split("\n\n")
    require(
        len(blocks) == len(re.findall(r"(?m)^\[", body)) == len(re.findall(r"(?m)^text:", body)),
        "malformed display section",
    )
    positions = defaultdict(list)
    for i, record in enumerate(bank):
        positions[record["text"]].append(i)
    items = []
    for number, block in enumerate(blocks):
        heading = f"[{number}]\ntext: "
        require(block.startswith(heading), "nonsequential display index")
        text, marker, _ = block[len(heading) :].partition("\nmetadata:")
        matches = positions[text.strip()]
        require(marker and len(matches) == 1, "ambiguous or absent prior record")
        i = matches[0]
        items.append({**bank[i], "record_index": i})
    return items


def validate_incoming(engine, incoming, episode):
    turns = episode["segment_turns"]
    identifiers = re.findall(r"(?m)^  dialogue_id: (\S+)", incoming)
    require(identifiers == [obs["dialogue_id"] for obs in turns], "wrong incoming dialogue IDs")
    numbers = [int(v) for v in re.findall(r"(?m)^Observation (\d+)$", incoming)]
    require(numbers == list(range(len(turns))), "missing or reordered observation")
    for n, obs in enumerate(turns):
        rendered = engine.format_observation_block(obs, n)
        require(rendered in incoming, "observation disagrees with the teacher prompt")


def pairs(root, engine):
    by_key = defaultdict(list)
    for line in episodes(root).read_text().splitlines():
        row = json.loads(line)
        if row["sample_id"] in SPEAKERS["train"]:
            by_key[row["sample_id"], row["session_id"]].append(row)
    items = []
    (teacher,) = (root / "benchmark/sft_data").glob("*/train.jsonl")
    for line in teacher.read_text().splitlines():
        row = json.loads(line)
        prefix, incoming = row["prompt"].rsplit("New incoming conversation:", 1)
        speaker = re.findall(r"user \(([^)]+)\):", incoming)[-1]
        session = re.search(r"session_id: (D[0-9]+)", incoming)[1]
        matches = by_key[speaker, session]
        require(len(matches) == 1, "missing or ambiguous training episode")
        validate_incoming(engine, incoming, matches[0])
        items.append((matches[0], row["completion"], prefix))
    return sorted(items, key=lambda item: (item[0]["data_name"], item[0]["episode_index"]))


def sources(record):
    meta = record["metadata"]
    return set(meta.get("source_dialogue_ids") or []) | set(meta.get("source_image_ids") or [])


def covered(bank):
    return set().union(*(sources(r) for r in bank))


def coverage(bank, clues):
    ids = covered(bank)
    return mean(len(q & ids) / len(q) for q in clues)


def apply(upstream, bank, episode, batch, displayed):
    # Give every call pristine objects. Also detect unexpected mutation inside the executor.
    inputs = (bank, episode["segment_turns"], displayed)
    old_records, turns, visible = deepcopy(inputs)
    records, log = upstream.apply_manager_action(
        old_records, turns, deepcopy(batch), related_old_memories=visible
    )
    require((old_records, turns, visible) == inputs, "executor mutated a replay input")
    require(log["valid_action"] and not log.get("fallback_applied"), "invalid transaction")
    require(len(log["actions"]) == len(batch.actions), "wrong action count")
    index = len(bank)
    seen = set()
    remapped = 0
    for act, receipt in zip(batch.actions, log["actions"], strict=True):
        require(receipt["valid"] and not receipt.get("fallback"), "unexpected fallback")
        if act.operation == "UPDATE":
            (local,) = act.target_memory_indices
            require(0 <= local < len(displayed), "target not displayed")
            target = displayed[local]["record_index"]
            require(receipt["resolved_target_record_indices"] == [target], "wrong update")
            require(target not in seen, "overlapping updates")
            seen.add(target)
            remapped += int(local != target)
        else:
            require(act.operation == "ADD", "unexpected teacher operation")
            target = index
            index += 1
        require(records[target]["text"] == act.text, "incorrect record content")
    require(len(records) == index, "bank size mismatch")
    require(
        all(old == records[i] for i, old in enumerate(bank) if i not in seen),
        "a non-target record changed",
    )
    return records, remapped


def probe_credit(credit, operations, deltas):
    """Compare routers on the same marginal vector under both signs of unit mass."""
    units = np.array([1.0, -1.0])
    e2, e3, e4 = [
        route(credit, name, [deltas, deltas], units, operations) for name in ("E2", "E3", "E4")
    ]
    return {
        "e2_e3": float(np.max(abs(e2 - e3))),
        "e3_e4": float(np.max(abs(e3 - e4))),
        "mass_error": max(float(np.max(abs(arr.sum(1) - units))) for arr in (e2, e3, e4)),
    }


def replay_history(engine, credit, series):
    bank, available, earlier, lost = [], set(), [], set()
    counts = Counter()
    probes = []
    for step, (episode, completion, prefix) in enumerate(series):
        require(step == episode["episode_index"], "unobserved training prefix")
        for obs in episode["segment_turns"]:
            counts["verified_observations"] += 1
            counts["shortened_observations"] += int(len(obs["text"].strip()) > 700)
            available.add(obs["dialogue_id"])
            available.update(im["img_id"] for im in obs.get("images", []))
        batch = engine.parse_manager_batch(completion)
        require(
            batch.valid and not engine.validate_manager_batch(batch, strict_schema=True),
            "invalid strict schema",
        )
        displayed = related(prefix, bank)
        new, remapped = apply(engine, bank, episode, batch, displayed)
        ops = [a.operation for a in batch.actions]
        counts.update(ops)
        counts["sessions"] += 1
        counts["displayed"] += len(displayed)
        counts["remapped"] += remapped
        counts["mixed"] += int("UPDATE" in ops and "ADD" in ops)
        for act in batch.actions:
            refs = sources(act.memory)
            counts["declared_links"] += len(refs)
            counts["unresolved_links"] += len(refs - available)
            counts["unlinked_writes"] += int(not refs)

        # Only use questions whose evidence has arrived by the end of this session.
        clues = []
        for q in episode["qa_group"]:
            group = set(q["clue"])
            require(
                group and group <= available and q["completion_turn"] <= episode["end_turn"],
                "unavailable question clue",
            )
            clues.append(group)
        current = covered(new)
        for j, group in enumerate(earlier):
            counts["later_session_checks"] += 1
            if not group <= current:
                lost.add(j)
        if clues:
            earlier.extend([q for q in clues if q <= current])
            counts["questions"] += len(clues)
            score = coverage(new, clues)
            deltas = []
            for i, op in enumerate(ops):
                subset = replace(batch, actions=batch.actions[:i] + batch.actions[i + 1 :])
                without, _ = apply(engine, bank, episode, subset, displayed)
                other = covered(without)
                delta = [len(q & current) - len(q & other) for q in clues]
                counts["questions_compared_" + op] += len(delta)
                counts["positive_" + op] += sum(d > 0 for d in delta)
                counts["negative_" + op] += sum(d < 0 for d in delta)
                deltas.append(score - coverage(without, clues))
                counts["omissions"] += 1
                counts["nonzero_" + op] += int(abs(deltas[-1]) > 1e-12)
            test = probe_credit(credit, ops, deltas)
            test["mixed"] = "UPDATE" in ops and "ADD" in ops
            probes.append(test)
        bank = new
    final = covered(bank)
    counts["final_records"] = len(bank)
    counts["fully_linked_at_arrival"] = len(earlier)
    counts["fully_linked_throughout"] = len(earlier) - len(lost)
    counts["still_fully_linked"] = sum(q <= final for q in earlier)
    return counts, probes


def check():
    start = clock()
    frozen, _ = verify()
    require(verify_tree(FIT) == frozen["spec"]["fit"], "different fit export")
    sys.path.insert(0, str((FIT / "benchmark/memengine/operation").resolve()))
    import memory_manager as engine

    credit = credit_module(FIT)
    totals, histories, tests = Counter(), [], []
    for _, series in groupby(pairs(FIT, engine), key=lambda item: item[0]["data_name"]):
        counts, probes = replay_history(engine, credit, series)
        totals.update(counts)
        histories.append(dict(counts))
        tests.extend(probes)
    require(len(histories) == 5 and totals["sessions"] == 69, "unexpected teacher coverage")
    require(
        totals["ADD"] == totals["final_records"] == 594 and totals["UPDATE"] == 17,
        "unexpected teacher operations",
    )
    diagnostic = {}
    for label, mixed in (("add_only", False), ("mixed", True)):
        subset = [t for t in tests if t["mixed"] == mixed]
        diagnostic[label] = {
            "sessions_with_questions": len(subset),
            "changed_e2_e3": sum(t["e2_e3"] > 1e-12 for t in subset),
            "changed_e3_e4": sum(t["e3_e4"] > 1e-12 for t in subset),
            "max_e2_e3": max(t["e2_e3"] for t in subset),
            "max_e3_e4": max(t["e3_e4"] for t in subset),
            "max_mass_error": max(t["mass_error"] for t in subset),
        }
    return {
        "scope": "Post-study training-only executor and routing diagnostic. No fitting.",
        "upstream": UPSTREAM,
        "freeze": frozen["digest"],
        "counts": dict(totals),
        "histories": histories,
        "credit_unit_probes": diagnostic,
        "cost": elapsed(start),
    }


if __name__ == "__main__":
    result = check()
    print(result["counts"], result["credit_unit_probes"], result["cost"])
    save(RESULTS / "teacher-replay.json", result)
