"""Check every improvement over the structural bound using binary restrictions.

Enumerate at most one batch's binary choices at a time. Recombine even and odd
counts by policy between batches. The portable record has no source text, labels,
examples, prompts, user information, or numerical model inputs.
"""

from __future__ import annotations

import argparse
import itertools
import json
import time
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

from memhelix.canonical import Questionnaire
from memhelix.evolution.index import Index
from memhelix.evolution.weights import supervised
from memhelix.spectrum import spectrum

from . import parity, seal
from .data import EPOCHS, histories
from .run import peak
from .streams import as_digits, logging, withdrawals

ROOT = Path("evidence")
ARCHIVE = "restrictions.json"


def unresolved():
    cases = {}
    for name in ("batch", "batch-orders"):
        blob = seal.unpack(ROOT / (name + ".json.gz"))
        if seal.digest(seal.stable(blob["records"])) != blob["result"]:
            raise ValueError("invalid queue data")
        for row in blob["records"]:
            for scenario, data in row["scenarios"].items():
                targets = {"controller": data["controller"], "queue": data["queue"]}
                targets.update({str(r["ordinal"]): r for r in data["requests"]})
                labels = {
                    k: v["structural_upper"]
                    for k, v in targets.items()
                    if v["structural_lower"] < v["structural_upper"]
                }
                if labels:
                    cases[(*seal.key(row), scenario)] = labels
    return cases


def transition(incumbent, weights, votes, axes):
    # Fit, edit and compare with plain Python arithmetic on the original votes.
    maxima = [row.index(max(row)) for row in weights]
    p = tuple(map(int, incumbent))
    gain = [row[j] - row[i] - 1 for row, i, j in zip(weights, p, maxima, strict=True)]
    q = list(p)
    for s in sorted(range(len(p)), key=gain.__getitem__, reverse=True)[:2]:
        if gain[s] > 0:
            q[s] = maxima[s]
    changes = []
    offset = 0
    for j, v in enumerate(votes):
        old, new = v.choices[p[v.state]], v.choices[q[v.state]]

        def vote(y):
            return (new == y) - (old == y)

        if j in axes:
            a, b = axes[j]
            replies = parity.options(v)
            low, high = vote(replies[a]), vote(replies[b])
            offset += low
            changes.append(high - low)
        else:
            offset += vote(v.known)
    return [as_digits(q), offset, changes]


def outcomes(previous, layer, width):
    if width > 12 or set(previous) != set(layer):
        raise ValueError("incorrect stage coverage")
    following = defaultdict(lambda: [0, 0])
    for incumbent, (even, odd) in previous.items():
        candidate, constant, changes = layer[incumbent]
        if len(changes) != width or any(type(c) is not int or abs(c) > 2 for c in changes):
            raise ValueError("impossible vote change")
        for bits in itertools.product((0, 1), repeat=width):
            margin = constant + sum(v * b for v, b in zip(changes, bits, strict=True))
            result = following[candidate if margin > 0 else incumbent]
            sign = sum(bits) % 2
            result[sign] += even
            result[1 - sign] += odd
    return dict(following)


def summarize(worlds, partition):
    if set(worlds) != set(partition):
        raise ValueError("incorrect projection")
    total = defaultdict(lambda: [0, 0])
    for p, (even, odd) in worlds.items():
        output = total[partition[p]]
        output[0] += even
        output[1] += odd
    return sorted(total.values())


def restrict(table, target, d):
    """Extract a binary restriction preserving a top-degree indicator product.

    A basis uses 1 and indicators of nonresidual replies at each coordinate.
    Try the residual alone first. If degree would fall, some top product uses
    a nonresidual reply here. Keeping that reply and the residual retains it.
    """

    def degree(stats):
        return spectrum(Questionnaire(stats, target=target)).degree

    if degree(table) != d:
        raise ValueError("wrong degree requested")
    axes = []
    live = table.copy()
    for t, votes in enumerate(parity.gates(table)):
        for j, v in enumerate(votes):
            if v.known is not None:
                continue
            # Nothing predicts this value. It realizes the residual class.
            residual = "_residual_"
            while residual in v.choices or residual == v.excluded:
                residual += "_"
            live.replace(replace(v, known=residual, excluded=None))
            if degree(live) == d:
                continue
            for i, y in enumerate(parity.options(v)[1:], 1):
                # All predictions other than y miss both retained labels.
                # Use one excluded symbol to represent them in this gate.
                choices = tuple(y if value == y else residual for value in v.choices)
                live.replace(replace(v, choices=choices, excluded=residual))
                if degree(live) == d:
                    axes.append([t, j, 0, i])
                    break
            else:
                raise ArithmeticError("no preserving binary reply pair")
    if len(axes) != d:
        raise ArithmeticError("nonminimal restriction")
    return axes


def construct(h, seed, scenario, labels):
    log, _ = logging(h, seed, supervised())
    log.retract(withdrawals(log, h.task, h.index, seed)[scenario])
    scopes = {r.q.scope for r in h.pending if r.q.scope}
    index = Index((*log.index.sources.values(), *(s for s in h.sources if s.scope in scopes)))
    pending = tuple(index.observe(r.q) for r in h.pending)
    table = log.table
    axes = parity.candidate(table)
    key = [h.task, h.index, seed, scenario]
    if set(labels.values()) == {len(axes)}:
        out = record(table, pending, axes, labels, key)
        if all(any(a != b for a, b in r["counts"]) for r in out["targets"].values()):
            out["method"] = "path"
            return out
    # Prefer a single disputed answer. Nonzero parity for it also gives a
    # witness for the tuple and controller. Check every other answer explicitly.
    first = next(
        (n for n in labels if n.isdigit()), "queue" if "queue" in labels else "controller"
    )
    target = (pending[int(first)],) if first.isdigit() else pending if first == "queue" else None
    axes = restrict(table, target, labels[first])
    out = record(table, pending, axes, labels, key)
    out["method"] = "degree"
    return out


def record(table, pending, axes, labels, identity):
    by_epoch = defaultdict(dict)
    rows = parity.gates(table)
    for t, j, a, b in sorted(axes):
        ballot = rows[t][j]
        if (
            ballot.known is not None
            or a == b
            or j in by_epoch[t]
            or max(a, b) >= len(parity.options(ballot))
        ):
            raise ValueError("invalid binary restriction")
        by_epoch[t][j] = [a, b]
    weights = [list(x) for x in table.rule.prior]
    start = as_digits(tuple(r.index(max(r)) for r in weights))
    worlds = {start: [1, 0]}
    stages = []
    for t, votes in enumerate(rows):
        for v in table.rows.values():
            if v.epoch == t and v.split == "fit":
                for a, y in enumerate(v.choices):
                    if y == v.known:
                        weights[v.state][a] += 4
        layer = {p: transition(p, weights, votes, by_epoch[t]) for p in worlds}
        worlds = outcomes(worlds, layer, len(by_epoch[t]))
        stages.append(layer)
    results = {}
    for key in labels:
        classes = {}
        partition = {}
        for p in sorted(worlds):
            projected = tuple(v.choices[int(p[v.state])] for v in pending)
            value = (
                p if key == "controller" else projected if key == "queue" else projected[int(key)]
            )
            partition[p] = classes.setdefault(value, len(classes))
        results[key] = dict(partition=partition, counts=summarize(worlds, partition))
    return dict(
        key=identity,
        axes=sorted(axes),
        start=start,
        stages=stages,
        targets=results,
    )


def verify(case, labels):
    positions = {
        (t, j) for t, j, a, b in case["axes"] if a != b and min(t, j, a, b) >= 0 and t < EPOCHS
    }
    if (
        len(positions) != len(case["axes"])
        or set(labels.values()) != {len(positions)}
        or set(case["targets"]) != set(labels)
        or len(case["stages"]) != EPOCHS
    ):
        raise ValueError("unexpected restriction")
    worlds = {case["start"]: [1, 0]}
    work = 0
    for t, layer in enumerate(case["stages"]):
        width = sum(i == t for i, j in positions)
        work += len(worlds) * (1 << width)
        worlds = outcomes(worlds, layer, width)
    for key, data in case["targets"].items():
        signed = summarize(worlds, data["partition"])
        if (
            signed != data["counts"]
            or not any(a != b for a, b in signed)
            or [sum(v) for v in zip(*signed)] != [1 << (len(positions) - 1)] * 2
        ):
            raise ValueError(f"failed parity witness for {case['key']} {key}: {signed}")
    return work


def stamp():
    return seal.digest(
        [
            seal.verify(),
            *[
                seal.sha(Path(p).read_bytes())
                for p in (
                    __file__,
                    "study/parity.py",
                    "memhelix/canonical.py",
                    "memhelix/spectrum.py",
                    ROOT / "batch.json.gz",
                    ROOT / "batch-orders.json.gz",
                )
            ],
        ]
    )


def recreate(root, folder):
    cpu, wall = time.process_time(), time.perf_counter()
    seal.corpus(root)
    groups = unresolved()
    cases = []
    for task in sorted({k[0] for k in groups}):
        needed = {k[1] for k in groups if k[0] == task}
        for h in histories(root, task):
            if h.index not in needed:
                continue
            for k, labels in groups.items():
                if k[:2] != (task, h.index):
                    continue
                item = construct(h, k[2], k[3], labels)
                verify(item, labels)
                cases.append(item)
                print("Checked", k, len(item["axes"]), len(labels), item["method"], flush=True)
    if len(cases) != len(groups):
        raise ValueError("incomplete case list")
    folder.mkdir(parents=True, exist_ok=True)
    record = dict(
        stamp=stamp(),
        cases=cases,
        result=seal.digest(cases),
        cost=dict(cpu=time.process_time() - cpu, wall=time.perf_counter() - wall, peak=peak()),
    )
    (folder / ARCHIVE).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")


def check(folder):
    record = json.loads((folder / ARCHIVE).read_bytes())
    inputs = unresolved()
    if record["stamp"] != stamp() or seal.digest(record["cases"]) != record["result"]:
        raise ValueError("different certificate or verifier")
    if sorted(tuple(x["key"]) for x in record["cases"]) != sorted(inputs):
        raise ValueError("unverified original interval")
    earlier = json.loads((ROOT / "parity.json").read_bytes())
    masks, covered, comparisons = 0, 0, 0
    for case in record["cases"]:
        key = tuple(case["key"])
        masks += 1 << len(case["axes"])
        covered += len(case["targets"])
        comparisons += verify(case, inputs[key])
        if key[2] == 11:
            full = next(x for x in earlier["records"] if x["history"] == key[1])
            if sorted(full["axes"]) != case["axes"]:
                raise ValueError("different binary subcube")
            for k, v in case["targets"].items():
                name = "item_" + k if k.isdigit() else k
                if v["counts"] != full["projections"][name]["even_odd"]:
                    raise ValueError("direct enumeration gives different counts")
    print(
        len(inputs),
        "restrictions",
        covered,
        "targets",
        masks,
        "assignments",
        comparisons,
        "stage transitions",
        record["result"],
        record["cost"],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true")
    p.add_argument("--data", type=Path, default=Path("runs/public"))
    p.add_argument("--out", type=Path, default=Path("runs/restrictions"))
    a = p.parse_args()
    if a.run:
        recreate(a.data, a.out)
    check(a.out if a.run else ROOT)
