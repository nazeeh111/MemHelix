"""Aggregate numeric receipts, retaining paired users and seeds and rejected training costs."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from statistics import mean

import numpy as np

from memhelix.media import checksum

from .contract import SEEDS
from .freeze import RESULTS, TRAINING, unpack, verify
from .metrics import add_rates, paired
from .prepare import save

FIELDS = (
    "n",
    "correct",
    "f1",
    "action",
    "action_ok",
    "answer",
    "answer_ok",
    "negative",
    "positive",
    "supported",
    "unsupported",
    "abstain",
    "responded",
    "hit",
    "false_abstain",
    "refused",
    "exact",
    "error_correct",
    "error_abstained",
    "error_false_recall",
    "error_wrong_source",
    "error_retrieval",
    "error_extraction",
)
PERCENT = (
    "utility",
    "token_f1",
    "success",
    "answer_accuracy",
    "refusal",
    "false_abstention",
    "unsupported_rate",
    "hit3",
    "abstention",
    "exact_rate",
)


def summary_cost(rows):
    return {k: sum(r[k] for r in rows) for k in ("wall_s", "cpu_s")} | {
        "peak_rss_bytes": max(r["peak_rss_bytes"] for r in rows)
    }


def dist(values):
    a = np.asarray(values, float)
    return {
        "mean": float(a.mean()),
        "min": float(a.min()),
        "max": float(a.max()),
        "median": float(np.median(a)),
        "p95": float(np.percentile(a, 95)),
        "n": len(a),
    }


def group_key(part, row):
    if part == "migration":
        return ("missing" if row["missing"] else "complete") + "/" + row["arm"]
    if part == "online":
        return ("switching" if row["switching"] else "stable") + "/" + row["arm"]
    return row["reader"] + "/" + row["arm"]


def matrix(pairs, metric):
    keys = sorted({i for seed, i in pairs})
    return np.array([[pairs[seed, i][metric] for i in keys] for seed in SEEDS], float)


def aggregate(pairs, part, metric):
    rows = list(pairs.values())
    a = matrix(pairs, metric)
    summary = {"score": paired(a, 0), "per_seed": a.mean(axis=1).tolist()}
    totals = Counter()
    groups, delivery = defaultdict(Counter), defaultdict(Counter)
    for row in rows:
        totals.update({k: row.get(k, 0) for k in FIELDS})
        for k, v in row.get("by_group", {}).items():
            groups[k].update(v)
        for k, v in row.get("delivery", {}).items():
            delivery[k].update(v)
    summary["pooled"] = add_rates(totals)
    if part == "online":
        summary["pooled"] = {
            k: sum(r.get(k, 0) for r in rows)
            for k in (
                "n",
                "correct",
                "abstain",
                "available_signals",
                "pending",
                "first",
                "second",
                "unsupported",
            )
        }
        return summary
    summary["macro"] = {
        k: mean(vals) for k in PERCENT if (vals := [r[k] for r in rows if r.get(k) is not None])
    }
    if groups:
        summary["by_group"] = {k: add_rates(v) for k, v in groups.items()}
        summary["delivery"] = {k: add_rates(v) for k, v in delivery.items()}
        summary["storage"] = {
            k: mean(r[k] for r in rows)
            for k in (
                "keys",
                "cards",
                "index_bytes",
                "source_bytes",
                "served_words",
                "evidence_words",
            )
        }
        summary["plans"] = {
            plan: sum(r.get("plan_" + plan, 0) for r in rows)
            for plan in ("pointer", "full", "summary", "detail")
        }
    if part == "migration":
        for metric in ("retention", "later_retention", "rollback_retention"):
            summary[metric] = paired(matrix(pairs, metric), 0)
        summary["prefix"] = {
            k: sum(r[k] for r in rows)
            for k in (
                "prefix_probes",
                "useful",
                "retained",
                "remaining",
                "rolled",
                "violations",
                "verified_phases",
                "withdrawn",
            )
        }
        summary["integrity"] = {
            k: sum(c[k] for r in rows for c in r["checks"])
            for k in ("absent_ids", "absent_terms", "verified_corrections")
        }
        summary["work"] = {
            k: dist([r["switch"][k] for r in rows])
            for k in ("scanned", "reused", "rewritten", "excluded", "decoded_bytes")
        }
        summary["ms"] = {
            k.removesuffix("_ns"): dist([r[k] / 1e6 for r in rows])
            for k in ("wall_ns", "cpu_ns", "rollback_ns", "ingest_ns", "suffix_ns")
        }
        summary["ms"]["serve"] = dist([ns / 1e6 for r in rows for ns in r["latencies_ns"]])
        for stage in ("before", "after", "final"):
            summary[stage] = {k: dist([r[stage][k] for r in rows]) for k in rows[0][stage]}
    return summary


def comparisons(part, receipts):
    grouped = defaultdict(dict)
    for record in receipts:
        for row in record["rows"]:
            grouped[group_key(part, row)][row["seed"], record["i"]] = row
    public = part in ("gallery", "locomo")
    target = "token_f1" if public else "utility"
    # Exploratory decomposition of token F1, computed after all decisions.
    if public:
        for pairs in grouped.values():
            for row in pairs.values():
                row["positive_f1"] = (row["f1"] - row["refused"]) / row["positive"]
                row["always_decline"] = row["negative"] / row["n"]
    totals = {k: aggregate(v, part, target) for k, v in grouped.items()}
    if public:
        for k, pairs in grouped.items():
            totals[k]["positive_f1"] = paired(matrix(pairs, "positive_f1"), 0)
            totals[k]["always_decline"] = paired(matrix(pairs, "always_decline"), 0)
    protagonist = {"migration": "selective", "online": "online"}.get(
        part, "promoted" if public else "recursive"
    )
    differences = {}
    for name, rows in grouped.items():
        split, arm = name.split("/")
        if arm == protagonist:
            continue
        main = grouped[split + "/" + protagonist]
        assert main.keys() == rows.keys()
        fields = (
            (target, "retention", "later_retention", "rollback_retention")
            if part == "migration"
            else (target,)
        )
        if public:
            fields = (*fields, "positive_f1")
        differences[name] = {k: paired(matrix(main, k), matrix(rows, k)) for k in fields}
        if part == "migration":
            for k in ("wall_ns", "cpu_ns"):
                differences[name][k] = paired(matrix(main, k), matrix(rows, k))
    cost = summary_cost([r["cost"] for r in receipts])
    cost["setup"] = summary_cost([r["setup"] for r in receipts if r.get("setup")])
    cost["executions"] = sum(r["executions"] for r in receipts)
    if part not in ("migration", "online"):
        calls = [r["cost"] for rec in receipts for r in rec["rows"]]
        cost["counts"] = {
            k: sum(x[k] > 0 for x in calls)
            for k in ("write_ns", "rank_ns", "read_ns", "delivery_ns")
        }
        cost["cache_hits"] = sum(x["reused"] for x in calls)
        cost["time_s"] = {k: sum(x[k] for x in calls) / 1e9 for k in cost["counts"]}
    return {
        "estimator": target,
        "target": protagonist,
        "arms": totals,
        "contrasts": differences,
        "cost": cost,
    }


def training_report():
    data = unpack(TRAINING)
    result = {}
    for part, seed_data in data.items():
        processes, coverage, deployments, trial_log = [], Counter(), {}, []
        stages = defaultdict(list)
        counts = Counter()
        for seed, run in seed_data.items():
            selected = run["selected"]
            extra = run["extra"]
            processes.append(extra["process"])
            if "additional_process" in extra:
                processes.append(extra["additional_process"])
            by_name = run["log"]
            for name, row in by_name.items():
                info = row["info"]
                if "updates" in info:
                    counts["updates"] += info["updates"]
                    counts["head_updates"] += info.get("head_updates", 0)
                    counts["counterfactual_histories"] += info.get("diagnostic_histories", 0)
                    if info.get("proposal"):
                        counts["report_histories"] += 8
                    if "accepted" in info:
                        counts["gate_histories"] += 16 if part == "service" else 6
                        counts["guard_checks"] += 1
                        if not info["accepted"]:
                            counts["rejected_block_updates"] += info["updates"]
                            counts["rejected_head_updates"] += info.get("head_updates", 0)
                    if isinstance(info.get("counts"), dict):
                        counts.update(info["counts"])
                    elif name == "warm":
                        counts["teacher_turns"] += info["rows"]
                        counts["sft_updates"] += info["updates"]
                if "accepted" in info:
                    trial_log.append(
                        {
                            "seed": seed,
                            "name": name,
                            "patch": info.get("patch"),
                            "before": info["prior"],
                            "after": info["dev"],
                            "accepted": info["accepted"],
                            "safe": info["safe"],
                        }
                    )
                if name.startswith("all-"):
                    for label in ("support", "four_support"):
                        coverage.update({label + "_" + k: v for k, v in info[label].items()})
                if "search" in info:
                    for test in info["search"]:
                        counts["search_histories"] += 8 * test["searched"]
                        counts["gate_histories"] += 16
                        counts["guard_checks"] += 1
                        if name == "reglos":
                            counts["critic_histories"] += 16
                stages[name].append(row)
            if part == "service":
                deployed = selected["recursive"]
                deployments[seed] = {
                    "changed": deployed != selected["E0"],
                    "same_as": [
                        name
                        for name, v in selected.items()
                        if v == deployed and name != "recursive"
                    ],
                    "order": {
                        key: [by_name[f"{key}-{i}"]["info"]["patch"] for i in range(1, 5)]
                        for key in ("recursive", "fixed_proposer")
                    },
                    "retained": [
                        i for i in range(1, 5) if by_name[f"recursive-{i}"]["info"]["accepted"]
                    ],
                }
        by_stage = {}
        for name, rows in stages.items():
            c = summary_cost([r["cost"] for r in rows])
            c["trials"] = len(rows)
            c["accepted"] = sum(r["info"].get("accepted", False) for r in rows)
            c["updates"] = sum(r["info"].get("updates", 0) for r in rows)
            c["head_updates"] = sum(r["info"].get("head_updates", 0) for r in rows)
            c["zero_gradient_steps"] = sum(
                step["grad"] == 0 for r in rows for step in r["info"].get("trace", [])
            )
            by_stage[name] = c
        result[part] = {
            "process": summary_cost(processes),
            "by_stage": by_stage,
            "counts": dict(counts),
            "coverage": dict(coverage),
            "deployments": deployments,
            "trials": trial_log,
        }
    return result


def main():
    frozen, _ = verify()
    receipt = json.loads((RESULTS / "receipts.json").read_text())
    if receipt["freeze"] != frozen["digest"]:
        raise ValueError("wrong study")
    result = {"freeze": receipt["freeze"], "training": training_report(), "parts": {}}
    for part, info in receipt["parts"].items():
        path = RESULTS / (part + ".json.gz")
        if checksum(path.read_bytes()) != info["sha256"]:
            raise ValueError("receipt digest mismatch")
        records = unpack(path)
        result["parts"][part] = comparisons(part, records)
    save(RESULTS / "summary.json", result)
    with (RESULTS / "scores.csv").open("w", newline="") as fp:
        writer = csv.writer(fp, lineterminator="\n")
        writer.writerow(
            [
                "experiment",
                "condition",
                "arm",
                "metric",
                "mean",
                "lo",
                "hi",
                "seed_sd",
                "history_sd",
                "seeds",
                "histories",
                "delta_vs_arm",
                "delta_lo",
                "delta_hi",
                "target",
            ]
        )
        for part, table in result["parts"].items():
            for key, row in sorted(table["arms"].items()):
                main = row["score"]
                change = table["contrasts"].get(key, {}).get(table["estimator"], {})
                writer.writerow(
                    [
                        part,
                        *key.split("/"),
                        table["estimator"],
                        *(
                            main[k]
                            for k in (
                                "mean",
                                "lo",
                                "hi",
                                "seed_sd",
                                "history_sd",
                                "seeds",
                                "histories",
                            )
                        ),
                        *(change.get(k, "") for k in ("mean", "lo", "hi")),
                        table["target"],
                    ]
                )
    print("Computed", len(result["parts"]), "paired reports", result["freeze"])


if __name__ == "__main__":
    main()
