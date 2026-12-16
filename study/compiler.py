"""Post-registration algorithm checks. No held-out queries or new policy selection."""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import time
from dataclasses import replace
from pathlib import Path

from memhelix.canonical import Questionnaire
from memhelix.evolution.coupling import Dependence, project
from memhelix.evolution.gates import Ballot, Rule, table
from memhelix.evolution.index import Index, Observation, Question
from memhelix.evolution.weights import supervised

from . import seal
from .adapt import finals
from .data import SEEDS, N, histories
from .diagrams import compile_ordered
from .run import peak
from .streams import logging, withdrawals
from .tree import tree

METHODS = ("pairs", "ordered", "ranks")
GROUPS = {"tree": (2, 4, 5, 6, 7), "wide": (4, 16, 32, 64, 128), "collapse": (4, 16, 32, 64, 128)}
ALGORITHM = ("memhelix/canonical.py", "study/compiler.py", "study/tree.py", "study/diagrams.py")


def wide(n, collapse=False):
    """An early edit separates two parents with shared, later judgments."""
    ballots = [
        Ballot("f", 0, "fit", 0, ("a", "b", "c"), known="b"),
        Ballot("root", 0, "gate", 0, ("a", "b", "c"), excluded="a"),
        Ballot("g", 1, "fit", 0, ("a", "b", "c"), known="c"),
        Ballot("h", 1, "fit", 0, ("a", "b", "c"), known="c"),
    ]
    for j in range(n):
        ballots.append(
            Ballot(f"u{j}", 1, "gate", 0, ("a", "b", "c"), excluded="a" if collapse else None)
        )
        if collapse and j:
            ballots.append(Ballot(f"k{j}", 1, "gate", 0, ("a", "a", "c"), known="a"))
    obs = Observation(Question("pending", 1, "action"), ((),) * 3, ("x", "x", "y"), (None,) * 3, 0)
    return table(Rule(((1, 0, 0),)), 2, ballots), (obs,)


def build(method, stats, target):
    if method == "ranks":
        return Questionnaire(stats, target=target)
    reach = stats.solve()
    if method == "ordered":
        return compile_ordered(stats, reach, target)
    if method == "pairs":
        return Dependence(stats, reach, target)
    raise ValueError("unknown method")


def partition(ids):
    labels = {}
    return [labels.setdefault(v, len(labels)) for _, v in sorted(ids.items())]


def verify_world(stats, target, compiled, key):
    worlds = compiled.witness(key)
    a, b = worlds
    if {i for i, y in a[1].items() if b[1][i] != y} != {key}:
        raise ValueError("not a one-judgment witness")
    if project(a[0], target) == project(b[0], target):
        raise ValueError("witness projects to one output")
    for policy, world in worlds:
        scratch = stats.copy()
        if {k for k, v in scratch.rows.items() if v.split == "gate"} != world.keys():
            raise ValueError("incomplete assignment")
        for k, y in world.items():
            v = scratch.rows[k]
            if v.known not in (None, y) or v.excluded == y:
                raise ValueError("incompatible assignment")
            scratch.replace(replace(v, known=y, excluded=None))
        if scratch.solve().final != (policy,):
            raise ValueError("full training disagreed with the witness")


def compare(stats, target, *, repeats=1, allow_limit=False):
    samples = {k: [] for k in METHODS}
    results = {}
    for j in range(repeats):
        methods = METHODS[j % 3 :] + METHODS[: j % 3]
        for name in methods:
            if name in results and results[name] is None:
                continue
            start, cpu = time.perf_counter_ns(), time.process_time_ns()
            try:
                val = build(name, stats, target)
            except OverflowError as e:
                if not allow_limit or name != "pairs" or "coupled search" not in str(e):
                    raise
                val = None
            samples[name].append((time.process_time_ns() - cpu, time.perf_counter_ns() - start))
            if name in results and (val is None or val.fixed != results[name].fixed):
                raise ValueError("unstable solver")
            results[name] = val
    pair, ordered, fast = (results[k] for k in METHODS)
    if pair is not None and pair.fixed != fast.fixed or fast.fixed != ordered.fixed:
        raise ValueError("methods disagree on the essential set")
    if any(partition(a) != partition(b) for a, b in zip(fast.ids, ordered.ids, strict=True)):
        raise ValueError("different suffix partitions")
    if fast.fixed:
        verify_world(stats, target, fast, min(fast.fixed))
    return dict(
        fixed=len(fast.fixed),
        known=not bool(fast.fixed),
        policies=len(fast.reach.final),
        nodes=sum(map(len, fast.reach.layers)),
        pairs=None if pair is None else pair.pairs,
        pair_cap=pair is None,
        ordered_cells=ordered.cells,
        ordered_internal=ordered.internal,
        distinct_splits=fast.nonconstant,
        rank_entries=fast.levels,
        clock={
            k: dict(
                repeats=len(x),
                median_cpu_ms=statistics.median(c for c, _ in x) / 1e6,
                median_wall_ms=statistics.median(t for _, t in x) / 1e6,
                total_cpu_ms=sum(c for c, _ in x) / 1e6,
                total_wall_ms=sum(t for _, t in x) / 1e6,
            )
            for k, x in samples.items()
        },
    )


def synthetic(name, size):
    stats, target = tree(size) if name == "tree" else wide(size, name == "collapse")
    result = compare(stats, target, repeats=3, allow_limit=name == "tree" and size == 7)
    expected = 2**size - 1 if name == "tree" else size + int(name == "wide")
    if result["fixed"] != expected:
        raise ValueError("wrong fixed cost for the constructed function")
    return result


def training(h, old):
    """Reconstruct seed 11 with the original training-only data iterator."""
    log, _ = logging(h, SEEDS[0], supervised())
    dead = withdrawals(log, h.task, h.index, SEEDS[0])["random"]
    log.retract(dead)
    reach = log.table.solve()
    if old["possible"] != finals(reach) or old["removed"] != sorted(dead):
        raise ValueError("different frozen state")
    policy = compare(log.table, None)
    if policy["fixed"] != old["dependence"]["fixed"]:
        raise ValueError("different policy questionnaire")
    others = {t.q.scope for t in h.pending if t.q.scope}
    idx = Index((*log.index.sources.values(), *(s for s in h.sources if s.scope in others)))
    pending = None
    for t in h.pending:
        v = idx.observe(t.q)
        if len(reach.actions(v.state, v.choices)) > 1:
            pending = compare(log.table, (v,))
            break
    if (pending is None) != (old["pending"]["ambiguous"] == 0) or (
        pending is not None and pending["fixed"] != old["pending"]["fixed"]
    ):
        raise ValueError("different pending request")
    return dict(policy=policy, pending=pending)


def spec(phase):
    return {
        "phase": phase,
        "primary": seal.verify(),
        "algorithm": {name: seal.sha(Path(name).read_bytes()) for name in ALGORITHM},
        "parent": json.loads(Path("evidence/training.json").read_bytes())["artifacts"]["adapt"][
            "logical"
        ]
        if phase == "training"
        else None,
    }


def keys(phase):
    items = GROUPS if phase == "synthetic" else {k: range(n) for k, n in N.items()}
    return [f"{k}-{i}" for k, indices in items.items() for i in indices]


def cases(phase, root):
    if phase == "synthetic":
        for group, items in GROUPS.items():
            for n in items:
                yield f"{group}-{n}", (group, n)
        return
    trained = seal.unpack(Path("evidence/adapt.json.gz"))
    if seal.validate(trained, "adapt", seal.verify()) != spec(phase)["parent"]:
        raise ValueError("incorrect frozen parent")
    seal.corpus(root)
    earlier = {seal.key(r): r for r in trained["records"]}
    for task in N:
        for h in histories(root, task):
            original = earlier[(task, h.index, SEEDS[0])]["scenarios"]["random"]
            yield f"{task}-{h.index}", (h, original)


def verify(record, phase):
    if record["spec"] != spec(phase) or set(record["results"]) != set(keys(phase)):
        raise ValueError("mismatched compiler trial")
    if record["digest"] != seal.digest(seal.stable(record["results"])):
        raise ValueError("mismatched algorithm result")
    return record["digest"]


def run(phase, root, out):
    description = spec(phase)
    contract = seal.digest(description)
    folder = out / "checkpoints" / phase
    folder.mkdir(exist_ok=True, parents=True)
    records = {}
    start, cpu = time.perf_counter(), time.process_time()
    reused = 0
    for tag, args in cases(phase, root):
        path = folder / (tag + ".json.gz")
        if not path.exists():
            data = synthetic(*args) if phase == "synthetic" else training(*args)
            seal.pack(dict(tag=tag, contract=contract, record=data), path)
        else:
            reused += 1
        row = seal.unpack(path)
        if row["tag"] != tag or row["contract"] != contract:
            raise ValueError("stale compiler checkpoint")
        records[tag] = row["record"]
        if phase == "synthetic" or len(records) % 10 == 0:
            print(tag, len(records), round(time.perf_counter() - start, 2), "s", flush=True)
    blob = dict(
        spec=description,
        results=records,
        digest=seal.digest(seal.stable(records)),
        cost=dict(
            cpu=time.process_time() - cpu,
            wall=time.perf_counter() - start,
            peak=peak(),
            reused=reused,
            python=platform.python_version(),
        ),
    )
    print(verify(blob, phase))
    seal.pack(blob, out / f"compiler-{phase}.json.gz")
    return blob


def summary(blob):
    results = blob["results"]
    if blob["spec"]["phase"] == "synthetic":
        for k in keys("synthetic"):
            r = results[k]
            print(
                k,
                r["fixed"],
                r["pairs"],
                r["ordered_cells"],
                r["distinct_splits"],
                *(round(r["clock"][key]["median_cpu_ms"], 4) for key in METHODS),
            )
    else:
        for label in ("policy", "pending"):
            rows = [v[label] for v in results.values() if v[label] is not None]
            print(
                label,
                len(rows),
                sum(r["fixed"] > 0 for r in rows),
                *(
                    round(statistics.median(r["clock"][k]["median_cpu_ms"] for r in rows), 4)
                    for k in METHODS
                ),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["training", "synthetic"])
    parser.add_argument("--out", type=Path, default=Path("runs/compiler"))
    parser.add_argument("--data", type=Path, default=Path("runs/public"))
    parser.add_argument("--check", action="store_true")
    opts = parser.parse_args()
    if opts.check:
        blob = seal.unpack(Path("evidence") / f"compiler-{opts.phase}.json.gz")
        print(verify(blob, opts.phase))
    else:
        blob = run(opts.phase, opts.data, opts.out)
    summary(blob)
