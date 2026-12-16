"""Reconstruct matched gate effects and verify original controls in every history."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from . import gate_control as gates
from . import retail, seal
from .analysis import DRAWS, Bootstrap, counts, interval, scalar, write_csv
from .data import EPOCHS, TEST, N
from .evaluate import METRICS
from .matched import verified

METRICS_OUT = (
    "validated",
    "unconditional",
    "accuracy_gain",
    "recall_gain",
    "policy_changed",
    "action_changed",
    "decline_change",
)


def original(which):
    if which == "primary":
        raw = verified(gates.SOURCE, "score")
        return {seal.key(r): [r["scenarios"]["random"]["scores"]["first"]] for r in raw["records"]}
    raw = seal.unpack(gates.SOURCE / "retail-score.json.gz")
    lock = json.loads(retail.LOCK.read_bytes())
    result = retail.check_archive(raw, "score", lock["result"])
    if result != json.loads((gates.SOURCE / "retail.json").read_bytes())["result"]:
        raise ValueError("different original score digest")
    return {("dated", r["ordinal"], 0): [c["scores"] for c in r["cases"]] for r in raw["records"]}


def validate_path(k, recorded, fit):
    length = (EPOCHS if k[0] != "dated" else len(recorded)) + 1
    if len(fit) != len(recorded):
        raise ValueError("missing intervention")
    for r, x in zip(recorded, fit, strict=True):
        for field in ("validated", "always"):
            p = x[field]
            if len(p) != length or p[0] != r["policy"]["supervised"]:
                raise ValueError("different round count or prior")
            for a, b in zip(p, p[1:]):
                if len(b) != 8 or any(d not in "012345678" for d in b):
                    raise ValueError("invalid numerical policy")
                if sum(i != j for i, j in zip(a, b, strict=True)) > 2:
                    raise ValueError("edit budget exceeded")
        if x["validated"][-1] != r["policy"]["fresh"]:
            raise ValueError("different validated controller")
        if "truth_path" in r and x["validated"] != r["truth_path"]:
            raise ValueError("different validated path")


def verify_case(task, previous, fit, case, scores):
    complete = dict(previous["policy"], always=fit["always"][-1])
    current = case["scores"]
    if set(current) != {*gates.CONTROLS, "always"} or set(case["different"]) != set(gates.PAIRS):
        raise ValueError("missing control")
    for method in gates.CONTROLS:
        benchmark = dict(zip(METRICS, scores[method], strict=True))
        if current[method] != {m: benchmark[m] for m in gates.OUTCOMES}:
            raise ValueError("different original test scores")
    ref = current["fresh"]
    n, d = ref["n"], ref["nonempty"]
    if not n or (task != "dated" and n != TEST) or (task == "dated" and d != n):
        raise ValueError("incorrect denominators")
    for record in current.values():
        if record["n"] != n or record["nonempty"] != d or set(record) != set(gates.OUTCOMES):
            raise ValueError("different item counts")
        if not all(type(x) is int and 0 <= x <= n for x in record.values()):
            raise ValueError("invalid counts")
        refusals = n - d - record["false_recall"]
        if not (0 <= refusals <= record["declined"] <= n - record["useful"]):
            raise ValueError("invalid decline count")
        if record["correct"] != refusals + record["useful"]:
            raise ValueError("inconsistent total")
    for pair, (yes, no) in gates.PAIRS.items():
        different = case["different"][pair]
        changed = int(complete[yes] != complete[no])
        if different["policy"] != changed or not 0 <= different["actions"] <= n * changed:
            raise ValueError("inconsistent disagreements")
        for m in gates.OUTCOMES:
            if abs(current[yes][m] - current[no][m]) > different["actions"]:
                raise ValueError("too few disagreements")


def account(cases, pair):
    yes, no = gates.PAIRS[pair]
    a = [r["scores"][yes] for r in cases]
    b = [r["scores"][no] for r in cases]
    n = sum(x["n"] for x in a)
    nonempty = sum(x["nonempty"] for x in a)

    def delta(field):
        return sum(x[field] - y[field] for x, y in zip(a, b, strict=True))

    numbers = (
        sum(x["correct"] for x in a),
        sum(x["correct"] for x in b),
        delta("correct"),
        delta("useful"),
        sum(r["different"][pair]["policy"] for r in cases),
        sum(r["different"][pair]["actions"] for r in cases),
        delta("declined"),
    )
    denominators = (n, n, n, nonempty, len(a), n, n)
    return numbers, denominators


def estimates(task, trials):
    numerators, denominators = zip(*trials, strict=True)
    if task != "dated":
        return Bootstrap(task).compute(numerators, denominators)
    # A returning account contributes one mean, regardless of basket size or day count.
    n = len(trials)
    rates = np.array(numerators, dtype=float) / np.array(denominators)
    resampled = counts(n, 953821, DRAWS) @ rates / n
    limits = np.quantile(resampled, [0.025, 0.975], axis=0)
    return [
        (scalar(pt), scalar(lo), scalar(hi), "", "", DRAWS)
        for pt, lo, hi in zip(rates.mean(0), *limits, strict=True)
    ]


def study(which, folder):
    previous = gates.parents(which)
    original_scores = original(which)
    fit = gates.load(folder, which, "fit", previous)
    score = gates.load(folder, which, "score", previous, fit["result"])
    by_task = {k: [] for k in (N if which == "primary" else ["dated"])}
    if list(original_scores) != list(previous):
        raise ValueError("missing original cases")
    for k, a, b in zip(previous, fit["records"], score["records"], strict=True):
        validate_path(k, previous[k], a["cases"])
        if not original_scores[k] and k[0] == "dated":
            if b["cases"]:
                raise ValueError("results for nonreturning account")
            continue
        for x, y, z, w in zip(
            previous[k], a["cases"], b["cases"], original_scores[k], strict=True
        ):
            verify_case(k[0], x, y, z, w)
        by_task[k[0]].append(b["cases"])
    for task, histories in by_task.items():
        for pair in gates.PAIRS:
            trials = [account(group, pair) for group in histories]
            for j, (measure, est) in enumerate(
                zip(METRICS_OUT, estimates(task, trials), strict=True)
            ):
                yield dict(
                    task=task,
                    schedule=pair,
                    metric=measure,
                    histories_or_runs=len(histories),
                    pooled_count=sum(n[j] for n, d in trials),
                    pooled_total=sum(d[j] for n, d in trials),
                    **interval("rate", est),
                )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=Path("evidence"))
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    rows = [r for which in gates.SETS for r in study(which, a.folder)]
    path = a.folder / "gate.csv"
    if a.write:
        write_csv(path, rows)
    else:
        with path.open(newline="") as f:
            if list(csv.DictReader(f)) != [{k: str(v) for k, v in r.items()} for r in rows]:
                raise ValueError("different validation analysis")
    for r in rows:
        if r["metric"] in {"accuracy_gain", "action_changed"}:
            print(r["task"], r["schedule"], r["metric"], r["rate"], r["rate_lo"], r["rate_hi"])


if __name__ == "__main__":
    main()
