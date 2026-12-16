"""Secondary, training-only experiment on complete controllers and pending queues."""

import argparse
import time
from dataclasses import asdict
from pathlib import Path

from memhelix.canonical import Questionnaire
from memhelix.evolution.index import Index
from memhelix.evolution.weights import supervised
from memhelix.spectrum import budget

from . import seal, structure
from .adapt import finals
from .data import PENDING, SEEDS, N, histories
from .run import peak
from .streams import SCENARIOS, logging, withdrawals

ARCHIVE = "batch.json.gz"
SUPPORT = Path("evidence/structure.json.gz")
PLAN = (
    "docs/batch.md",
    "memhelix/spectrum.py",
    "memhelix/canonical.py",
    "study/batch.py",
)
MAX_REPLIES = 256


def reference():
    ref = seal.unpack(SUPPORT)
    result = structure.validate(ref)
    stamp = seal.digest([result, [seal.sha(Path(f).read_bytes()) for f in PLAN]])
    return stamp, ref["records"]


def measure(stats, target, ordinal=None):
    cpu, wall = time.process_time_ns(), time.perf_counter_ns()
    result = asdict(budget(stats, target=target, max_replies=MAX_REPLIES))
    # Distribute only the number of labels and aggregate work, no source identifiers.
    result.pop("ask")
    result["clock"] = {
        "cpu_ns": time.process_time_ns() - cpu,
        "wall_ns": time.perf_counter_ns() - wall,
    }
    if ordinal is not None:
        result["ordinal"] = ordinal
    return result


def probe(h, old):
    c, t = time.process_time(), time.perf_counter()
    log, _ = logging(h, SEEDS[0], supervised())
    removals = withdrawals(log, h.task, h.index, SEEDS[0])
    pending = {r.q.scope for r in h.pending if r.q.scope}
    extra = [s for s in h.sources if s.scope in pending]
    if len(h.pending) != PENDING:
        raise ValueError("unexpected queue size")
    cases = {}
    for name, dead in removals.items():
        live = log.copy()
        live.retract(dead)
        graph = live.table.solve()
        baseline = old["scenarios"][name]
        if sorted(dead) != baseline["removed"] or finals(graph) != baseline["possible"]:
            raise ValueError("different controller or withdrawal")
        index = Index((*live.index.sources.values(), *extra))
        queue = tuple(index.observe(r.q) for r in h.pending)
        individual = []
        merged = set()
        for i, obs in enumerate(queue):
            if len(graph.actions(obs.state, obs.choices)) > 1:
                individual.append(measure(live.table, (obs,), i))
                merged.update(Questionnaire(live.table, target=(obs,)).fixed)
        fixed = Questionnaire(live.table, target=queue).fixed
        if fixed != merged:
            raise ValueError("queue support differs from individual union")
        cases[name] = dict(
            controller=measure(live.table, None),
            queue=measure(live.table, queue),
            requests=individual,
        )
    return dict(
        task=h.task,
        history=h.index,
        seed=SEEDS[0],
        scenarios=cases,
        runtime=dict(cpu=time.process_time() - c, wall=time.perf_counter() - t),
    )


def validate_row(r, previous=None):
    s, t = r["structural_lower"], r["structural_upper"]
    if not 0 <= s <= r["lower"] <= r["upper"] <= t <= r["fixed"]:
        raise ValueError("bounds not nested")
    if r["degree"] is not None and not 0 <= r["degree"] <= r["lower"]:
        raise ValueError("inconsistent degree")
    if r["degree"] is None and not r["capped"]:
        raise ValueError("missing degree")
    if r["cases"] > MAX_REPLIES or (r["cases"] and s == t):
        raise ValueError("unplanned search")
    if previous is not None:
        for name, key in (
            ("fixed", "fixed"),
            ("structural_lower", "lower"),
            ("structural_upper", "upper"),
        ):
            if r[name] != previous[key]:
                raise ValueError("earlier structural result did not reproduce")
        if r["degree"] is not None and r["degree"] < previous["degree"]:
            raise ValueError("degree below previous lower bound")


def validate(row, original):
    if seal.key(row) != seal.key(original) or set(row["scenarios"]) != set(SCENARIOS):
        raise ValueError("different paired histories")
    for name, result in row["scenarios"].items():
        ref = original["scenarios"][name]
        validate_row(result["controller"], ref["controller"])
        queue = result["queue"]
        validate_row(queue)
        pending = result["requests"]
        for r, old in zip(pending, ref["requests"], strict=True):
            if old["ordinal"] != r["ordinal"]:
                raise ValueError("different request")
            validate_row(r, old)
        if not (
            max((r["fixed"] for r in pending), default=0)
            <= queue["fixed"]
            <= min(sum(r["fixed"] for r in pending), result["controller"]["fixed"])
        ):
            raise ValueError("inconsistent support size")
        if max((r["lower"] for r in pending), default=0) > queue["upper"]:
            raise ValueError("joint plan cheaper than necessary single cost")
        if queue["lower"] > result["controller"]["upper"]:
            raise ValueError("controller plan cheaper than necessary queue cost")


def check(folder):
    stamp, originals = reference()
    blob = seal.unpack(folder / ARCHIVE)
    if blob["stamp"] != stamp or seal.digest(seal.stable(blob["records"])) != blob["result"]:
        raise ValueError("different audit calculation")
    for row, prev in zip(blob["records"], originals, strict=True):
        validate(row, prev)
    return blob


def run(root, out):
    cpu, wall = time.process_time(), time.perf_counter()
    stamp, originals = reference()
    earlier = {seal.key(r): r for r in originals}
    seal.corpus(root)
    rows = []
    reused = 0
    for task in N:
        for h in histories(root, task):
            key = (task, h.index, SEEDS[0])
            path = out / "checkpoints" / f"{task}-{h.index}.json.gz"
            if not path.exists():
                r = probe(h, earlier[key])
                validate(r, earlier[key])
                seal.pack(dict(stamp=stamp, row=r), path)
            else:
                reused += 1
            item = seal.unpack(path)
            if item["stamp"] != stamp:
                raise ValueError("stale audit checkpoint")
            validate(item["row"], earlier[key])
            rows.append(item["row"])
        print("Verified", task, len(rows), flush=True)
    if list(map(seal.key, rows)) != list(earlier):
        raise ValueError("incomplete input coverage")
    result = seal.digest(seal.stable(rows))
    cost = dict(
        cpu=time.process_time() - cpu, wall=time.perf_counter() - wall, peak=peak(), reused=reused
    )
    seal.pack(dict(stamp=stamp, records=rows, result=result, cost=cost), out / ARCHIVE)
    print("Completed", check(out)["result"], cost)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true")
    p.add_argument("--data", type=Path, default=Path("runs/public"))
    p.add_argument("--out", type=Path, default=Path("runs/batch"))
    a = p.parse_args()
    if a.run:
        run(a.data, a.out)
    else:
        print("Verified", check(Path("evidence"))["result"])
