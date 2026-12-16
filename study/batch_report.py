"""Count shared labels and recompute paired intervals for the queue experiment."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np

from . import batch
from .analysis import Bootstrap, interval, write_csv
from .data import N
from .streams import SCENARIOS


def counts(items):
    disputed = [x for x in items if x["fixed"]]
    return {
        "targets": len(items),
        "disputed": len(disputed),
        "structural_exact": sum(x["structural_lower"] == x["structural_upper"] for x in disputed),
        "with_degree": sum(
            max(x["structural_lower"], x["degree"] or 0) == x["structural_upper"] for x in disputed
        ),
        "with_first": sum(x["lower"] == x["upper"] for x in disputed),
        "strict": sum(x["upper"] < x["fixed"] for x in disputed),
        "fixed": sum(x["fixed"] for x in disputed),
        "lower": sum(x["lower"] for x in disputed),
        "upper": sum(x["upper"] for x in disputed),
        "searched": sum(x["cases"] > 0 for x in disputed),
        "replies": sum(x["cases"] for x in disputed),
        "capped": sum(x["capped"] for x in items),
        "transitions": sum(x["transitions"] for x in items),
        "cpu_ns": sum(x["clock"]["cpu_ns"] for x in items),
        "wall_ns": sum(x["clock"]["wall_ns"] for x in items),
    }


def outcomes(x):
    joint = x["queue"]
    single = x["requests"]
    separate = sum(r["fixed"] for r in single)
    return {
        "disputed": len(single),
        "separate": separate,
        "joint": joint["fixed"],
        "duplicates": separate - joint["fixed"],
        "joint_lower": joint["lower"],
        "joint_upper": joint["upper"],
        "minimum_saved": joint["fixed"] - joint["upper"],
        "policy_extra_fixed": x["controller"]["fixed"] - joint["fixed"],
    }


def paired(task, group):
    values = [outcomes(r) for r in group]
    b = Bootstrap(task, 1)
    data = np.asarray([list(row.values()) for row in values])
    rows = {}
    for key, result in zip(values[0], b.compute(data, 1), strict=True):
        rows.update(interval(key, result))
    return rows


def derive(records):
    tallies, rates = [], []
    for case in SCENARIOS:
        for task in [*N, "all"]:
            group = [r["scenarios"][case] for r in records if task == "all" or task == r["task"]]
            prefix = dict(task=task, intervention=case, histories=len(group))
            for target in ("controller", "requests", "queue"):
                items = (
                    [i for r in group for i in r["requests"]]
                    if target == "requests"
                    else [r[target] for r in group]
                )
                tallies.append(dict(**prefix, target=target, **counts(items)))
            if task != "all":
                rates.append(dict(**prefix, **paired(task, group)))
    return tallies, rates


def report(folder, write=False):
    data = batch.check(folder)
    tallies, estimates = derive(data["records"])
    for name, rows in (("batch", tallies), ("queue", estimates)):
        path = folder / (name + ".csv")
        if write:
            write_csv(path, rows)
        else:
            with path.open(newline="") as f:
                if list(csv.DictReader(f)) != [{k: str(v) for k, v in r.items()} for r in rows]:
                    raise ValueError("different queue estimates")
    print(data["result"], data["cost"])
    for r in tallies:
        if r["task"] == "all":
            print(
                r["intervention"],
                r["target"],
                {
                    k: v
                    for k, v in r.items()
                    if k not in ("task", "intervention", "target", "histories")
                },
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=Path("evidence"))
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    report(a.folder, a.write)
