"""Account-weighted paired contrasts for chronological basket completion."""

import argparse
import json
from pathlib import Path

import numpy as np

from . import retail, seal
from .analysis import counts, write_csv
from .evaluate import METRICS

DRAWS = 5000


def per_account(fitted, tested):
    totals = dict(
        accounts=len(fitted),
        returning=0,
        later_days=0,
        later_items=0,
        repeated_decisions=0,
        retained_cases=0,
        stale=0,
        tested_stale=0,
        known=0,
        definite_errors=0,
        contradictions=0,
        unique=0,
        kept=0,
        eligible=0,
    )
    examples = []
    for model, log in zip(fitted, tested, strict=True):
        k = len(model["cases"])
        if not log["n"]:
            if log["cases"]:
                raise ValueError("empty evaluation history")
            continue
        n = log["n"]
        totals["returning"] += 1
        totals["later_days"] += log["days"]
        totals["later_items"] += n
        totals["repeated_decisions"] += n * k
        totals["retained_cases"] += k
        values = []
        for case, test in zip(model["cases"], log["cases"], strict=True):
            row = {m: dict(zip(METRICS, s, strict=True)) for m, s in test["scores"].items()}
            policy = case["policy"]
            blind, certain = row["unique_policy"], row["consistent"]
            stale = int(policy["cited"] != policy["fresh"])
            tested_stale = int(policy["tested"] != policy["fresh"])
            totals["stale"] += stale
            totals["tested_stale"] += tested_stale
            totals["known"] += certain["definite"]
            totals["definite_errors"] += certain["definite"] - certain["correct"]
            totals["contradictions"] += certain["wrong_replay"]
            totals["unique"] += blind["definite"]
            totals["kept"] += certain["kept"]
            totals["eligible"] += certain["kept_base"]
            if (
                blind["definite"] != n * int(len(case["possible"]) == 1)
                or certain["definite"] < blind["definite"]
                or certain["correct"] > row["fresh"]["correct"]
                or certain["wrong_replay"]
            ):
                raise ValueError("inconsistent action counts")
            v = {
                "citation_policy_error": stale,
                "tested_policy_error": tested_stale,
                "tested_action_error": row["tested"]["wrong_replay"] / n,
                "citation_action_error": row["cited"]["wrong_replay"] / n,
                "known": certain["definite"] / n,
                "unique": blind["definite"] / n,
                "gain": (certain["definite"] - blind["definite"]) / n,
                "ambiguous": certain["ambiguous"] / n,
                "decline": certain["declined"] / n,
                "incorrect_value": certain["wrong_value"] / n,
                "without_source": certain["no_source"] / n,
                "previously_available": certain["kept_base"] / n,
                "still_correct": certain["kept"] / n,
            }
            matched = test["matched"]
            for key in ("certified_base", "certified_kept", "item_base", "item_kept"):
                v[key] = matched[key] / n
                totals[key] = totals.get(key, 0) + matched[key]
            if not (
                matched["item_kept"]
                <= matched["certified_kept"]
                <= matched["certified_base"]
                <= certain["kept_base"]
                and matched["item_kept"] <= matched["item_base"] <= matched["certified_base"]
            ):
                raise ValueError("impossible retention")
            for m in retail.METHODS:
                v["accuracy_" + m] = row[m]["correct"] / n
                if m != "fresh":
                    v["full_minus_" + m] = (row["fresh"]["correct"] - row[m]["correct"]) / n
            values.append(v)
        examples.append({key: np.mean([v[key] for v in values]) for key in values[0]})
    return totals, examples


def intervals(examples):
    # Average within account first. The only bootstrap units are accounts.
    n = len(examples)
    if not n:
        raise ValueError("no returning accounts")
    keys = list(examples[0])
    raw = np.array([[row[k] for k in keys] for row in examples])
    means = raw.mean(0)
    bootstrap = counts(n, 953821, DRAWS) @ raw / n
    lo, hi = np.quantile(bootstrap, [0.025, 0.975], axis=0)

    def rounded(x):
        return round(float(x), 8)

    out = [
        dict(metric=k, accounts=n, mean=rounded(pt), lo=rounded(low), hi=rounded(high))
        for k, pt, low, high in zip(keys, means, lo, hi, strict=True)
    ]
    # Paired ratio of account averages. Omit a rate when the original base is empty.
    for key, success, baseline in (
        ("retention", "still_correct", "previously_available"),
        ("certified_retention", "certified_kept", "certified_base"),
        ("item_retention", "item_kept", "item_base"),
    ):
        a, b = keys.index(success), keys.index(baseline)
        valid = bootstrap[:, b] > 0
        if means[b] > 0:
            q = np.quantile(bootstrap[valid, a] / bootstrap[valid, b], [0.025, 0.975])
            out.append(
                dict(
                    metric=key,
                    accounts=n,
                    mean=rounded(means[a] / means[b]),
                    lo=rounded(q[0]),
                    hi=rounded(q[1]),
                )
            )
    return out


def costs(blob):
    records = blob["records"]
    out = dict(blob["cost"])
    out["jobs_cpu_s"] = round(sum(r["runtime"]["cpu"] for r in records), 6)
    out["jobs_wall_s"] = round(sum(r["runtime"]["wall"] for r in records), 6)
    out["worker_peak_bytes"] = max(r["runtime"]["peak"] for r in records)
    out["events"] = {}
    for k in sorted({m for r in records for m in r["clock"]}):
        measures = [r["clock"][k] for r in records if k in r["clock"]]
        cpu, wall, n = map(sum, zip(*measures))
        out["events"][k] = dict(n=n, cpu_ms=cpu / 1e6, wall_ms=wall / 1e6)
    if "storage" in records[0]:
        out["bytes_summed"] = {
            k: sum(r["storage"][k] for r in records) for k in records[0]["storage"]
        }
    return out


def report(folder):
    fitted = seal.unpack(folder / "retail-adapt.json.gz")
    lock = retail.training_receipt(fitted)
    if lock != json.loads(retail.LOCK.read_bytes()):
        raise ValueError("pre-evaluation lock mismatch")
    later = seal.unpack(folder / "retail-score.json.gz")
    result = retail.check_archive(later, "score", lock["result"])
    totals, rows = per_account(fitted["records"], later["records"])
    stats = dict(
        training=lock,
        result=result,
        counts=totals,
        training_cost=costs(fitted),
        scoring_cost=costs(later),
        draws=DRAWS,
    )
    return stats, intervals(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=Path("evidence"))
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    values, table = report(a.folder)
    summary = a.folder / "retail.json"
    path = a.folder / "retail.csv"
    if a.write:
        write_csv(path, table)
        summary.write_text(json.dumps(values, indent=2, sort_keys=True) + "\n")
    else:
        import csv

        with path.open(newline="") as f:
            expected = list(csv.DictReader(f))
        if (
            expected != [{k: str(v) for k, v in item.items()} for item in table]
            or json.loads(summary.read_bytes()) != values
        ):
            raise ValueError("chronology analysis mismatch")
    print(values["counts"])


if __name__ == "__main__":
    main()
