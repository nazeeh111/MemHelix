"""Paired resampling of fixed, shared and adaptive audit costs over orderings."""

import argparse
import csv
from pathlib import Path

import numpy as np

from . import batch, batch_report, batch_seeds, seal
from .analysis import Bootstrap, interval, write_csv
from .data import SEEDS, N
from .streams import SCENARIOS


class Combined(Bootstrap):
    """Independent history clusters per task, with shared order-seed draws."""

    def __init__(self, tasks, seeds):
        self.seeds = seeds
        self.w = np.column_stack([Bootstrap(t, seeds).w for t in tasks])


def observations(group):
    values = {k: (v, 1) for k, v in batch_report.outcomes(group).items()}
    for target in ("controller", "queue", "requests"):
        items = group[target] if target == "requests" else [group[target]]
        stats = batch_report.counts(items)
        for k in ("structural_exact", "with_degree", "with_first", "strict", "searched", "capped"):
            values[target + "_" + k] = (stats[k], stats["disputed"])
        values[target + "_additional_exact"] = (
            stats["with_first"] - stats["structural_exact"],
            stats["disputed"],
        )
        values[target + "_adaptive_improvement"] = (
            sum(x["structural_upper"] - x["upper"] for x in items),
            1,
        )
    return values


def calculate(records):
    extra, totals = SEEDS[1:], SEEDS
    for case in SCENARIOS:
        raw = {k: observations(r["scenarios"][case]) for k, r in records.items()}
        for label, seeds in (("extra", extra), ("all", totals)):
            for identity in [*N, "all"]:
                tasks = list(N) if identity == "all" else [identity]
                selected = [raw[t, i, s] for t in tasks for i in range(N[t]) for s in seeds]
                data = np.array([list(r.values()) for r in selected], dtype=np.int64)
                numerator = data[:, :, 0]
                denominator = data[:, :, 1]
                b = Combined(tasks, len(seeds))
                estimates = b.compute(numerator, denominator)
                for j, (metric, estimate) in enumerate(zip(selected[0], estimates, strict=True)):
                    yield dict(
                        task=identity,
                        intervention=case,
                        orders=label,
                        metric=metric,
                        histories=sum(N[t] for t in tasks),
                        seeds=len(seeds),
                        total=int(numerator[:, j].sum()),
                        denominator=int(denominator[:, j].sum()),
                        **interval("mean", estimate),
                    )


def run(folder, first, write=False):
    base = batch.check(first)
    other = batch_seeds.check(folder)
    records = {seal.key(row): row for r in (base, other) for row in r["records"]}
    if set(records) != set(seal.keys("adapt")):
        raise ValueError("unpaired history or seed")
    rows = list(calculate(records))
    path = folder / "queue-orders.csv"
    if write:
        write_csv(path, rows)
    else:
        with path.open(newline="") as f:
            if list(csv.DictReader(f)) != [{k: str(v) for k, v in r.items()} for r in rows]:
                raise ValueError("different paired outcome estimates")
    for r in rows:
        if (
            r["task"] == "all"
            and (r["intervention"] == "random" or r["metric"].endswith("_with_first"))
            and (
                r["metric"] in {"joint", "separate", "duplicates", "joint_upper", "minimum_saved"}
                or r["metric"].endswith(
                    ("_with_first", "_structural_exact", "_with_degree", "_strict")
                )
            )
        ):
            print(
                *(
                    r[k]
                    for k in (
                        "orders",
                        "intervention",
                        "metric",
                        "total",
                        "denominator",
                        "mean",
                        "mean_lo",
                        "mean_hi",
                    )
                )
            )
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--first", type=Path, default=Path("evidence"))
    p.add_argument("--folder", type=Path, default=Path("evidence"))
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    run(a.folder, a.first, a.write)
