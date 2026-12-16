"""Sensitivity of queue guarantees to the remaining original orderings.

Use the same pending items as the single-seed study. No later questions,
revealed feedback from acquisition, or scored outcomes are read here.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import multiprocessing
import time
from collections import defaultdict
from pathlib import Path

from memhelix.canonical import Questionnaire
from memhelix.evolution.index import Index
from memhelix.evolution.weights import supervised

from . import batch, seal
from .adapt import finals
from .data import PENDING, SEEDS, N, histories
from .run import checkpoint, peak, read
from .streams import SCENARIOS, logging, withdrawals

NAME = "batch-orders.json.gz"


def reference():
    ref = seal.unpack(Path("evidence/adapt.json.gz"))
    receipt = seal.validate(ref, "adapt", seal.verify())
    expected = {}
    for r in ref["records"]:
        if r["seed"] == SEEDS[0]:
            continue
        expected[seal.key(r)] = {
            name: (
                c["removed"],
                c["possible"],
                c["dependence"]["fixed"],
                c["pending"]["ambiguous"],
            )
            for name, c in r["scenarios"].items()
        }
    stamp = seal.digest(
        [
            receipt,
            [
                seal.sha(Path(f).read_bytes())
                for f in (*batch.PLAN, __file__, "docs/queue-robustness.md")
            ],
        ]
    )
    return stamp, expected


def validate(row, expected):
    if set(row["scenarios"]) != set(SCENARIOS):
        raise ValueError("missing comparison")
    for name, case in row["scenarios"].items():
        _, _, old, disputed = expected[name]
        if len(case["requests"]) != disputed or case["controller"]["fixed"] != old:
            raise ValueError("earlier record mismatch")
        ordinals = [r["ordinal"] for r in case["requests"]]
        if ordinals != sorted(set(ordinals)) or not set(ordinals) <= set(range(PENDING)):
            raise ValueError("duplicate or invalid query")
        sizes = [r["fixed"] for r in case["requests"]]
        if not max(sizes, default=0) <= case["queue"]["fixed"] <= min(sum(sizes), old):
            raise ValueError("invalid union")
        if max((r["lower"] for r in case["requests"]), default=0) > case["queue"]["upper"]:
            raise ValueError("invalid individual bounds")
        if case["queue"]["lower"] > case["controller"]["upper"]:
            raise ValueError("unnecessary work for controller projection")
        for target in [case["controller"], case["queue"], *case["requests"]]:
            batch.validate_row(target)


def compute(h, seed, expected, path, stamp):
    c, t = time.process_time(), time.perf_counter()
    log, _ = logging(h, seed, supervised())
    extra = {r.q.scope for r in h.pending if r.q.scope}
    samples = tuple(s for s in h.sources if s.scope in extra)
    cases = {}
    for name, dead in withdrawals(log, h.task, h.index, seed).items():
        live = log.copy()
        live.retract(dead)
        reach = live.table.solve()
        removed, policies, _, _ = expected[name]
        if sorted(dead) != removed or finals(reach) != policies:
            raise ValueError("withdrawal or policies do not match original")
        idx = Index((*live.index.sources.values(), *samples))
        queue = tuple(idx.observe(q.q) for q in h.pending)
        if len(queue) != PENDING:
            raise ValueError("incomplete queue")
        questions = []
        active = set()
        for i, v in enumerate(queue):
            if len(reach.actions(v.state, v.choices)) > 1:
                questions.append(batch.measure(live.table, (v,), i))
                active.update(Questionnaire(live.table, target=(v,)).fixed)
        if active != Questionnaire(live.table, target=queue).fixed:
            raise ValueError("inconsistent union")
        cases[name] = dict(
            controller=batch.measure(live.table, None),
            requests=questions,
            queue=batch.measure(live.table, queue),
        )
    row = dict(
        task=h.task,
        history=h.index,
        seed=seed,
        scenarios=cases,
        runtime=dict(cpu=time.process_time() - c, wall=time.perf_counter() - t, peak=peak()),
    )
    validate(row, expected)
    seal.pack(dict(stamp=stamp, row=row), path)
    return seal.key(row)


def check(folder):
    stamp, expected = reference()
    blob = seal.unpack(folder / NAME)
    if (
        stamp != blob["stamp"]
        or list(map(seal.key, blob["records"])) != list(expected)
        or seal.digest(seal.stable(blob["records"])) != blob["result"]
    ):
        raise ValueError("changed queue analysis")
    for row in blob["records"]:
        validate(row, expected[seal.key(row)])
    return blob


def run(root, out, jobs):
    start, cpu = time.perf_counter(), time.process_time()
    stamp, expected = reference()
    seal.corpus(root)
    folder = out / "checkpoints"
    pending = {}
    reused = 0
    counts = defaultdict(int)
    ctx = multiprocessing.get_context("spawn")
    with concurrent.futures.ProcessPoolExecutor(max_workers=jobs, mp_context=ctx) as pool:
        for task in N:
            for h in histories(root, task):
                for seed in SEEDS[1:]:
                    k = task, h.index, seed
                    p = checkpoint(folder, k)
                    counts[k] += 1
                    if p.exists():
                        validate(read(p, stamp, k), expected[k])
                        reused += 1
                        continue
                    pending[pool.submit(compute, h, seed, expected[k], p, stamp)] = k
        if list(counts) != list(expected) or set(counts.values()) != {1}:
            raise ValueError("cohort mismatch")
        for i, f in enumerate(concurrent.futures.as_completed(pending), 1):
            if f.result() != pending[f]:
                raise ValueError("wrong task")
            if i % 25 == 0 or i == len(pending):
                print(
                    i + reused, "of", len(expected), round(time.perf_counter() - start), flush=True
                )
    rows = [read(checkpoint(folder, k), stamp, k) for k in expected]
    cost = dict(
        cpu=time.process_time() - cpu + sum(r["runtime"]["cpu"] for r in rows),
        wall=time.perf_counter() - start,
        peak=max([peak()] + [r["runtime"]["peak"] for r in rows]),
        workers=jobs,
        reused=reused,
    )
    result = seal.digest(seal.stable(rows))
    seal.pack(dict(stamp=stamp, records=rows, cost=cost, result=result), out / NAME)
    print("Verified", check(out)["result"], cost)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true")
    p.add_argument("--data", type=Path, default=Path("runs/public"))
    p.add_argument("--out", type=Path, default=Path("runs/batch-orders"))
    p.add_argument("--jobs", type=int, default=2)
    a = p.parse_args()
    if a.run:
        run(a.data, a.out, a.jobs)
    else:
        print("Verified", check(Path("evidence"))["result"])
