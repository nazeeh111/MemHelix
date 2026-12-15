"""Build disjoint histories without reading the final evaluation partitions.

Only public training records are used here. History membership and query choice
are fixed before labels reach either policy improvement or promotion.
"""

from __future__ import annotations

import csv
import hashlib
import json
import random
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from memhelix.evolution.index import Evidence, Question

REPOS = {
    "clinc": ("clinc/oos-eval", "828f8093932c8fe6ca7936c3d2e52903b1c523de"),
    "tasks": ("PolyAI-LDN/task-specific-datasets", "57ec275d8078af65b7731c2a98be812d844a6d6b"),
    "sgd": (
        "google-research-datasets/dstc8-schema-guided-dialogue",
        "e852981ae34990f4358979625854259302feaa78",
    ),
}
GROUPS = {"clinc": (10, 4), "bank": (7, 5)}
N = {"clinc": 40, "bank": 35, "sgd": 40, "studio": 32}
EPOCHS = 6
BLOCK = 12
LEARN = EPOCHS * BLOCK * 2
SUPPORT = 60
PENDING = 12
TEST = 40
SEEDS = (11, 23, 37, 53, 71)


def randomizer(*args):
    seed = json.dumps(args, separators=(",", ":")).encode()
    return random.Random(int.from_bytes(hashlib.sha256(seed).digest(), "big"))


def norm(s):
    return " ".join(s.casefold().split())


@dataclass(frozen=True, slots=True)
class Trial:
    q: Question
    label: str
    conflict: bool = False


@dataclass(frozen=True, slots=True)
class History:
    task: str
    index: int
    sources: tuple[Evidence, ...]
    learning: tuple[Trial, ...]
    pending: tuple[Trial, ...]
    last: int
    classes: tuple[str, ...] = ()


def clinc_partition(root, split):
    """Stream one top-level array. No deserialization of other partitions."""
    # The repository uses a single JSON file with arrays under disjoint keys.
    # Iterate line-by-line so the caller never receives any other labels.
    import re

    pattern = re.compile(r'^\s*"' + re.escape(split) + r'"\s*:\s*\[')
    with (Path(root) / "clinc/data/data_full.json").open(encoding="utf8") as f:
        for line in f:
            if pattern.match(line):
                group = ["["]
                for row in f:
                    group.append(row)
                    if row.rstrip().endswith("]") or row.rstrip().endswith("],"):
                        # Only an unindented top-level close can end this array.
                        if row.strip().rstrip(",") == "]" and len(row) - len(row.lstrip()) <= len(
                            line
                        ) - len(line.lstrip()):
                            return json.loads("".join(group).strip().rstrip(","))
    raise ValueError("missing CLINC partition")


def intent_rows(root, task, split):
    if task == "clinc":
        return clinc_partition(root, split)
    if task != "bank":
        raise ValueError("unknown intent task")
    with (Path(root) / f"tasks/banking_data/{split}.csv").open(encoding="utf8") as f:
        return [(r["text"], r["category"]) for r in csv.DictReader(f)]


def unique(rows, skip=()):
    by_label = defaultdict(list)
    seen = set(skip)
    for text, label in rows:
        key = norm(text)
        if key and key not in seen:
            by_label[label].append(text)
            seen.add(key)
    return by_label


def group_intents(task, by_label):
    groups, _ = GROUPS[task]
    result = [[] for _ in range(groups)]
    labels = sorted(by_label, key=lambda k: (-len(by_label[k]), k))
    for i, label in enumerate(labels):
        g = i % groups if i // groups % 2 == 0 else groups - 1 - i % groups
        result[g].append(label)
    return result


def intent_buckets(root, task, stage):
    by_label = unique(intent_rows(root, task, "train"))
    groups, reps = GROUPS[task]
    if stage not in ("prior", "practice", "adapt") or (task == "bank" and stage != "adapt"):
        raise ValueError("unknown partition or attempt to tune on the transfer task")
    start, end = {"prior": (0, 18), "practice": (18, 34), "adapt": (34, None)}[stage]
    if task == "bank":
        start = 0
    if stage != "adapt":
        reps = 1
    for g, labels in enumerate(group_intents(task, by_label)):
        rows = []
        for label in labels:
            pool = by_label[label].copy()
            randomizer(task, "intent", label).shuffle(pool)
            rows.extend((text, label) for text in pool[start:end])
        randomizer(task, stage, g).shuffle(rows)
        for i in range(reps):
            yield g * reps + i, tuple(labels), rows[i::reps]


def intent_history(task, h, classes, rows):
    if len(rows) < SUPPORT + LEARN + PENDING:
        raise ValueError(f"too few records in {task} {h}: {len(rows)}")
    evidence = tuple(Evidence(f"e{i}", i + 1, x, y) for i, (x, y) in enumerate(rows[:SUPPORT]))
    # Odd ticks are queries, even ticks are reserved for receipt delivery.
    trials = tuple(
        Trial(Question(f"q{i}", SUPPORT + 1 + 2 * i, x), y)
        for i, (x, y) in enumerate(rows[SUPPORT : SUPPORT + LEARN + PENDING])
    )
    return History(task, h, evidence, trials[:LEARN], trials[LEARN:], trials[-1].q.at + 1, classes)


def sgd_case(dialogue, rng):
    """Uniformly choose a carry-over question, prioritizing conflicting prior values.

    The state annotation is read only for the chosen question. Inputs are slot
    mentions from strictly earlier turns and the current utterance. A dialogue
    is used for one question, so two roles never share the same dialogue.
    """
    sources = defaultdict(list)
    candidates = []
    for i, turn in enumerate(dialogue["turns"]):
        role = "user" if turn["speaker"] == "USER" else "offer"
        for frame in turn["frames"]:
            service = frame["service"]
            explicitly = {a["slot"] for a in frame["actions"] if a["slot"]}
            if role == "user":
                for (name, slot), seen in sources.items():
                    prior = [e for e in seen if e[0] < i]
                    if name == service and slot not in explicitly and prior:
                        different = len({e[3] for e in prior}) > 1
                        candidates.append(
                            (different, tuple(prior), i, slot, turn["utterance"], frame)
                        )
            for action in frame["actions"]:
                slot = action["slot"]
                if (
                    not slot
                    or slot in {"intent", "service"}
                    or action["act"] not in {"INFORM", "OFFER", "CONFIRM", "SELECT"}
                ):
                    continue
                for val in action["canonical_values"]:
                    if norm(val):
                        sources[service, slot].append((i, role, turn["utterance"], norm(val)))
    if not candidates:
        return None
    conflict, prior, t, slot, utterance, frame = rng.choice(
        [x for x in candidates if x[0]] or candidates
    )
    values = frame["state"]["slot_values"].get(slot, [])
    return conflict, prior, t, slot, utterance, norm(values[0]) if values else ""


def sgd_pool(root, stage):
    directory, start, end = {
        "prior": ("train", 0, 12),
        "practice": ("train", 12, 24),
        "adapt": ("train", 24, None),
        "evaluate": ("test", 0, None),
    }[stage]
    paths = sorted((Path(root) / "sgd" / directory).glob("dialogues_*.json"))[start:end]
    pool = []
    for f in paths:
        for dialogue in json.loads(f.read_bytes()):
            item = sgd_case(dialogue, randomizer("sgd", stage, dialogue["dialogue_id"]))
            if item:
                pool.append(item)
    randomizer("sgd", "order", stage).shuffle(pool)
    return pool


def sgd_rows(rows, *, offset=0, prefix=""):
    out, trials = [], []
    cursor = offset
    for n, (conflict, prior, t, slot, utterance, label) in enumerate(rows):
        scope = f"{prefix}d{n}"
        for j, (step, role, text, value) in enumerate(prior):
            out.append(
                Evidence(f"{scope}-{j}", cursor + 1 + step, slot + " " + text, value, scope, role)
            )
        q = Question(f"{prefix}q{n}", cursor + 1 + t, slot + " " + utterance, scope)
        trials.append(Trial(q, label, conflict))
        cursor = q.at + 1
    return tuple(out), tuple(trials), cursor


def histories(root, task, stage="adapt"):
    if task == "studio":
        from .studio import studio_history

        if stage not in ("practice", "adapt"):
            raise ValueError("generated data never used for the prior")
        for h in range(N[task] if stage == "adapt" else 4):
            yield studio_history(h, stage)
    elif task == "sgd":
        pool = sgd_pool(root, stage)
        n = N[task] if stage == "adapt" else 8
        stride = LEARN + PENDING
        if len(pool) < n * stride:
            raise ValueError(f"insufficient SGD dialogues in {stage}: {len(pool)}")
        for h in range(n):
            records = pool[h * stride : (h + 1) * stride]
            sources, trials, at = sgd_rows(records[:LEARN])
            later, pending, end = sgd_rows(records[LEARN:], offset=at, prefix="u")
            yield History(task, h, sources + later, trials, pending, end)
    else:
        for i, classes, rows in intent_buckets(root, task, stage):
            yield intent_history(task, i, classes, rows)
