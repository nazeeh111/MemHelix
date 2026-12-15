"""Read-only supplemental budget study. Never loads the reserved evaluation queries."""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import asdict
from pathlib import Path

from memhelix.evolution.audit import outcomes
from memhelix.evolution.index import Index
from memhelix.evolution.weights import supervised
from memhelix.strategy import schedule

from . import seal
from .adapt import finals, request
from .data import SEEDS, N, histories, randomizer
from .instruments import meter
from .streams import logging, withdrawals

SPEC = Path("evidence/structure-freeze.json")
SEED = SEEDS[0]


def spec():
    return dict(
        parent=seal.verify(),
        seed=SEED,
        files={
            k: seal.sha(Path(k).read_bytes())
            for k in (
                "study/structure.py",
                "study/tree.py",
                "memhelix/strategy.py",
                "docs/questionnaires.md",
            )
        },
    )


def register():
    data = spec()
    with SPEC.open("x", encoding="utf8") as f:
        json.dump(dict(spec=data, digest=seal.digest(data)), f, sort_keys=True, indent=2)
        f.write("\n")
    print(seal.digest(data))


def verify():
    obj = json.loads(SPEC.read_bytes())
    if obj["spec"] != spec() or obj["digest"] != seal.digest(obj["spec"]):
        raise ValueError("invalid supplemental measurement plan")
    return obj["digest"]


def probe(log, labels, h, scenario):
    key = (h.task, h.index, SEED, scenario)
    tie = {k: randomizer("tie", *key, k).random() for k in sorted(log.table.rows)}
    extra = set(t.q.scope for t in h.pending if t.q.scope)
    sources = list(log.index.sources.values()) + [s for s in h.sources if s.scope in extra]
    index = Index(sources)
    reach = log.table.solve()
    clock = {}
    with meter(clock, "controller"):
        controller = schedule(log.table, tie=tie)
    rows = []
    asks = []
    for j, trial in enumerate(h.pending):
        view = index.observe(trial.q)
        if len(reach.actions(view.state, view.choices)) == 1:
            continue
        with meter(clock, "request"):
            result = schedule(log.table, target=(view,), tie=tie)
        rows.append(dict(ordinal=j, **asdict(result)))
        if len(rows) == 1:
            with meter(clock, "resolve"):
                scratch = log.table.copy()
                previous = result
                while previous.ask is not None:
                    asks.append(previous.ask)
                    request(scratch, previous.ask, labels)
                    result = schedule(scratch, target=(view,), tie=tie)
                    if result.upper >= previous.upper:
                        raise ValueError("stated upper bound increased under its own query")
                    previous = result
                if len(outcomes(scratch.solve(), (view,))) != 1:
                    raise ValueError("unresolved pending decision")
    return dict(
        possible=finals(reach),
        controller=asdict(controller),
        requests=rows,
        asks=asks,
        clock=clock,
    )


def one(h):
    t, c = time.perf_counter(), time.process_time()
    log, labels = logging(h, SEED, supervised())
    cases = {}
    for name, ids in withdrawals(log, h.task, h.index, SEED).items():
        repaired = log.copy()
        repaired.retract(ids)
        cases[name] = dict(removed=sorted(ids), **probe(repaired, labels, h, name))
    return dict(
        task=h.task,
        history=h.index,
        seed=SEED,
        scenarios=cases,
        runtime=dict(cpu=time.process_time() - c, wall=time.perf_counter() - t),
    )


def validate(obj):
    if (
        obj["freeze"] != verify()
        or seal.digest(seal.stable(obj["records"])) != obj["result"]
        or list(map(seal.key, obj["records"])) != seal.keys("reader")
    ):
        raise ValueError("invalid structural results")
    return obj["result"]


def pair(supplement, adaptation):
    """Require exact agreement with the separately logged primary experiment."""
    validate(supplement)
    main = {seal.key(r): r for r in adaptation["records"]}
    for row in supplement["records"]:
        fact = main[seal.key(row)]["scenarios"]
        for case, r in row["scenarios"].items():
            core = fact[case]
            if not (
                r["removed"] == core["removed"]
                and r["possible"] == core["possible"]
                and r["controller"]["fixed"] == core["dependence"]["fixed"]
                and len(r["requests"]) == core["pending"]["ambiguous"]
            ):
                raise ValueError("primary and supplemental records differ")
            if r["requests"]:
                g = core["pending"]["initial"]
                a = r["requests"][0]
                if not (
                    a["fixed"] == g["relevant"]
                    and a["upper"] >= g["lower"]
                    and a["lower"] <= g["worst"]
                    and len(r["asks"]) <= a["upper"]
                ):
                    raise ValueError("adaptive cost certificates conflict")


def run(root, out):
    started = time.perf_counter()
    start_cpu = time.process_time()
    stamp = verify()
    seal.corpus(root)
    dest = out / "structure.json.gz"
    if dest.exists():
        print("Verified", validate(seal.unpack(dest)))
        return
    values = []
    for task in N:
        for h in histories(root, task):
            path = out / "checkpoints" / "structure" / f"{task}-{h.index:03d}.json.gz"
            if not path.exists():
                seal.pack(dict(stamp=stamp, row=one(h)), path)
            row = seal.unpack(path)
            if row["stamp"] != stamp or seal.key(row["row"]) != (task, h.index, SEED):
                raise ValueError("incorrect checkpoint")
            values.append(row["row"])
            print("structural budgets", len(values), "/", sum(N.values()), task, flush=True)
    obj = dict(
        freeze=stamp,
        records=values,
        result=seal.digest(seal.stable(values)),
        cost=dict(cpu=time.process_time() - start_cpu, wall=time.perf_counter() - started),
    )
    validate(obj)
    seal.pack(obj, dest)
    print("Verified", validate(seal.unpack(dest)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("register", "run"))
    p.add_argument("--data", type=Path, default=Path("runs/public"))
    p.add_argument("--out", type=Path, default=Path("runs/controlled"))
    a = p.parse_args()
    if a.action == "register":
        register()
    else:
        run(a.data, a.out)
