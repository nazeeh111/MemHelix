"""Secondary analysis of frozen scores. Separate correct values from correct declines."""

import argparse
import csv
from pathlib import Path

import numpy as np

from . import seal
from .analysis import Bootstrap, cells, interval, vector, write_csv
from .data import N
from .matched import verified


def compare(task, scores):
    boot = Bootstrap(task)
    base = np.array([r["fresh"] for r in scores])
    rows = []
    for control in ("supervised", "first_round", "unvalidated"):
        reference = np.array([r[control] for r in scores])
        for metric in ("n", "nonempty", "empty_target"):
            if not np.array_equal(vector(base, metric), vector(reference, metric)):
                raise ValueError("unpaired outcomes")
        n = vector(base, "n")
        active = vector(base, "nonempty")
        empty = vector(base, "empty_target")
        if not np.array_equal(n, active + empty):
            raise ValueError("invalid partition")
        for values in (base, reference):
            if np.any(vector(values, "ambiguous")) or not np.array_equal(
                vector(values, "correct"),
                vector(values, "useful") + empty - vector(values, "false_recall"),
            ):
                raise ValueError("incomplete binary responses")
        delta = base - reference
        correct = vector(delta, "correct")
        useful = vector(delta, "useful")
        declines = correct - useful
        changes = {
            "accuracy": (correct, n),
            "useful_recall": (useful, active),
            "true_decline_rate": (declines, empty),
            "value_contribution": (useful, n),
            "decline_contribution": (declines, n),
        }
        num, den = zip(*changes.values(), strict=True)
        estimates = boot.compute(np.column_stack(num), np.column_stack(den))
        for name, (count, target), estimate in zip(
            changes, changes.values(), estimates, strict=True
        ):
            rows.append(
                dict(
                    task=task,
                    method="fresh",
                    reference=control,
                    metric=name,
                    difference=int(sum(count)),
                    denominator=int(sum(target)),
                    **interval("rate", estimate),
                )
            )
    return rows


def run(folder, write=False):
    score = verified(folder, "score")
    if [seal.key(r) for r in score["records"]] != seal.keys("score"):
        raise ValueError("unexpected histories")
    rows = []
    for task in N:
        scores = [r["scenarios"]["random"]["scores"]["first"] for r in cells(score, task)]
        rows.extend(compare(task, scores))
    path = folder / "diagnostics.csv"
    if write:
        write_csv(path, rows)
    else:
        with path.open(newline="") as f:
            actual = list(csv.DictReader(f))
        if actual != [{k: str(v) for k, v in r.items()} for r in rows]:
            raise ValueError("different decision breakdown")
    print(f"Checked {len(rows)} paired contrasts on the original scores.")
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    run(Path("evidence"), p.parse_args().write)
