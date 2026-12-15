"""Verify completeness, denominators, pairing, costs and hashes independently of plotting."""

from __future__ import annotations

import csv
import json
from collections import Counter
from math import isclose
from statistics import mean

from memhelix.media import checksum

from .contract import SEEDS
from .freeze import COUNT, RESULTS, TRAINING, unpack, verify
from .prepare import save
from .reindex import OUTPUT as REINDEX_LEDGER
from .reindex import summarize as reindex_summary
from .retraining import compare as compare_training
from .retraining import matched


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(record, part, selected):
    items = record["rows"]
    keys = {(row["seed"], row["arm"], row.get("reader"), row.get("missing")) for row in items}
    if part == "migration":
        expected = {
            (s, a, None, m)
            for s in SEEDS
            for a in ("selective", "rebuild", "old")
            for m in (True, False)
        }
    elif part == "online":
        expected = {(s, a, None, None) for s in SEEDS for a in ("online", "frozen")}
    else:
        track = "gallery" if part in {"locomo", "gallery"} else "service"
        expected = {
            (s, a, r, None)
            for s in SEEDS
            for a in selected[track][str(s)]
            for r in ("linear", "quadratic")
        }
    require(len(keys) == len(items) and keys == expected, "unpaired or missing cells")
    for row in items:
        require(isclose(row["correct"] / row["n"], row["utility"]), "utility denominator")
        require(row["n"] > 0 and row["correct"] <= row["n"], "invalid count")
        if part == "online":
            require(
                row["n"] == 14 and row["first"] + row["second"] == row["correct"], "online sum"
            )
            require(
                row["available_signals"] + row["pending"] + row["abstain"] == 14,
                "unaccounted online action",
            )
            continue
        require(row["responded"] + row["abstain"] == row["n"], "response accounting")
        require(row["positive"] + row["negative"] == row["n"], "missing probe")
        require(row["action_ok"] + row["answer_ok"] == row["correct"], "outcome count")
        require(row["unsupported"] + row["supported"] == row["responded"], "support count")
        require(
            sum(n for k, n in row.items() if k.startswith("error_")) == row["n"],
            "error accounting",
        )
        if part == "migration":
            require(0 < row["useful"] <= row["prefix_probes"], "invalid retention base")
            require(
                row["violations"] == 0 and len(row["checks"]) == 4, "incomplete integrity check"
            )
            for i, c in enumerate(row["checks"]):
                expected_d = 3 if i < 2 else 5
                require(
                    c["valid"]
                    and c["absent_ids"] == c["retired"] == c["absent_terms"] == expected_d,
                    "retired sources or postings",
                )
                require(c["verified_corrections"] == (1 if i < 2 else 2), "replacement count")
            require(len(row["latencies_ns"]) == row["n"] == 46, "missing serving observation")
            work = row["switch"]
            require(
                work["reused"] + work["rewritten"] + work["excluded"] == work["scanned"],
                "switch ledger",
            )
            if row["arm"] == "rebuild":
                require(
                    work["excluded"] == row["expired"] and work["decoded_bytes"] > 0,
                    "rebuild availability",
                )
            elif row["arm"] == "selective":
                require(work["decoded_bytes"] == work["excluded"] == 0, "wrong selective handling")
        else:
            require(sum(g["n"] for g in row["by_group"].values()) == row["n"], "group coverage")
            if part in ("service", "shift"):
                require(row["n"] == 46 and row["negative"] == 8, "generated task definition")
                require(
                    [row["delivery"][k]["n"] for k in ("before", "after", "still_pending")]
                    == [6, 6, 2],
                    "paired temporal coverage",
                )
    if part == "migration":
        for seed in SEEDS:
            paired = [r for r in items if r["seed"] == seed]
            require(len({r["useful"] for r in paired}) == 1, "unequal useful denominator")
            for key in ("retained", "remaining", "rolled", "correct", "responded", "hit"):
                values = {r["arm"] + str(r["missing"]): r[key] for r in paired}
                require(values["oldTrue"] == values["oldFalse"], "expiry changed unchanged system")
                require(
                    values["selectiveTrue"] == values["selectiveFalse"] == values["rebuildFalse"],
                    "eligible evidence mismatch",
                )
    if part in ("service", "shift", "locomo", "gallery"):
        require(
            sum(not r["cost"]["reused"] for r in items) == record["executions"], "cache accounting"
        )


def verify_rankings(service, models):
    """Recompute all edit scores with the recorded reports and the proper ranker."""
    initial = service["selected"]["E0"]
    for method in ("recursive", "fixed_proposer"):
        parent = initial
        attempted = []
        for i in range(1, 5):
            record = service["log"][f"{method}-{i}"]
            info = record["info"]
            proposal = info["proposal"]
            require(record["parent"] == parent, "wrong candidate parent")
            ranker = models[initial if method == "fixed_proposer" else parent]
            edit, scores = ranker.propose(
                proposal["report"], exclude=(*attempted, "contrast", "replay")
            )
            archived = proposal["probabilities"]
            require(edit == info["patch"] and scores.keys() == archived.keys(), "ranking mismatch")
            require(
                all(
                    isclose(v, archived[k], rel_tol=1e-10, abs_tol=1e-12)
                    for k, v in scores.items()
                ),
                "ranking probabilities changed",
            )
            require(info["head_updates"] == 8 and info["updates"] == 10, "training budget")
            require(info["accepted"] == (i == 1), "recheck shared-first acceptance")
            require(i != 1 or edit == "concepts", "recheck first choice")
            attempted.append(edit)
            if info["accepted"]:
                parent = record["key"]
        require(parent == service["selected"][method], "retained ranker mismatch")


def check_replay(seal):
    upstream = json.loads((RESULTS / "upstream.json").read_text())
    data = json.loads((RESULTS / "teacher-replay.json").read_text())
    require(
        data["freeze"] == seal and data["upstream"] == upstream["upstream"],
        "teacher execution not bound to the release",
    )
    totals = Counter()
    for row in data["histories"]:
        totals.update(row)
        require(row["final_records"] == row["ADD"], "teacher record count")
        require(row["omissions"] == row["ADD"] + row.get("UPDATE", 0), "missing omission")
        require(
            row["still_fully_linked"] <= row["fully_linked_at_arrival"] <= row["questions"],
            "invalid clue counts",
        )
    require(dict(totals) == data["counts"] and len(data["histories"]) == 5, "teacher totals")
    require(totals["sessions"] == upstream["validated_batches"], "teacher session count")
    for op, n in upstream["teacher_actions"].items():
        require(totals[op] == n, "teacher operation count")
    require(totals["unresolved_links"] == totals["unlinked_writes"] == 0, "unlinked teacher")
    require(totals["verified_observations"] == 998, "unmatched teacher turns")
    for row in data["histories"]:
        require(
            row["fully_linked_throughout"] <= row["still_fully_linked"],
            "intermediate coverage exceeds endpoint",
        )
        require(
            row["shortened_observations"] <= row["verified_observations"],
            "observation length counts",
        )
        for op in ("ADD", "UPDATE"):
            require(
                row.get("positive_" + op, 0) + row.get("negative_" + op, 0)
                <= row.get("questions_compared_" + op, 0),
                "signed clue counts",
            )
    require(totals["nonzero_UPDATE"] == 0, "revisit omission finding")
    probes = data["credit_unit_probes"]
    for label, n in (
        ("mixed", totals["mixed"]),
        ("add_only", totals["sessions"] - totals["mixed"]),
    ):
        probe = probes[label]
        require(
            probe["sessions_with_questions"] == n and probe["max_mass_error"] < 1e-6,
            "unit probe coverage or mass error",
        )
        require(
            0 <= probe["changed_e2_e3"] <= n and 0 <= probe["changed_e3_e4"] <= n,
            "unit probe bounds",
        )
    require(probes["add_only"]["changed_e2_e3"] == 0, "revisit ADD-only result")
    return totals["omissions"]


def check_csv(summary):
    """Bind each published score, interval and paired contrast to its proper cell."""
    missing = {(part, key) for part, stats in summary["parts"].items() for key in stats["arms"]}
    count = len(missing)
    with (RESULTS / "scores.csv").open(newline="") as source:
        for row in csv.DictReader(source):
            key = row["condition"] + "/" + row["arm"]
            cell = row["experiment"], key
            require(cell in missing, "unknown or repeated CSV row")
            missing.remove(cell)
            stats = summary["parts"][row["experiment"]]
            require(
                row["metric"] == stats["estimator"] and row["target"] == stats["target"],
                "CSV metric or contrast label",
            )
            score = stats["arms"][key]["score"]
            for k in ("mean", "lo", "hi", "seed_sd", "history_sd", "seeds", "histories"):
                require(float(row[k]) == score[k], "CSV estimate disagrees with summary")
            effect = stats["contrasts"].get(key, {}).get(stats["estimator"], {})
            for field, metric in (
                ("delta_vs_arm", "mean"),
                ("delta_lo", "lo"),
                ("delta_hi", "hi"),
            ):
                observed = float(row[field]) if row[field] else None
                require(observed == effect.get(metric), "CSV contrast disagrees with summary")
    require(not missing, "missing CSV rows")
    return count


def check_reindex(seal):
    """Recompute the equal-evidence comparison from every archived history."""
    report = json.loads((RESULTS / "reindex.json").read_text())
    require(report["freeze"] == seal, "reindex control does not match study")
    require(checksum(REINDEX_LEDGER.read_bytes()) == report.pop("sha256"), "reindex digest")
    reconstructed = reindex_summary(unpack(REINDEX_LEDGER))

    def compare(left, right):
        if isinstance(left, dict):
            require(left.keys() == right.keys(), "reindex summary keys")
            for k in left:
                compare(left[k], right[k])
        elif isinstance(left, float):
            require(isclose(left, right, abs_tol=1e-12), "reindex numerical mismatch")
        else:
            require(left == right, "reindex summary changed")

    compare(reconstructed, report)
    return report["cases"]


def check_retraining(frozen, models, training):
    """Check that the saved fingerprints describe the original published ledger."""
    report = json.loads((RESULTS / "retraining.json").read_text())
    require(report["freeze"] == frozen["digest"], "retraining seal")
    require(report["unique_checkpoints"] == len(models), "retraining weight count")
    expected = compare_training(training, training)
    require(expected["stages"] == report["stages"], "retraining stage coverage")
    if matched(report):
        require(expected["records"] == report["records"], "unverified training match")
    return {"stages": report["stages"], "exact_match": matched(report)}


def check():
    frozen, models = verify()
    selection = frozen["spec"]["selected"]
    summary = json.loads((RESULTS / "summary.json").read_text())
    receipts = json.loads((RESULTS / "receipts.json").read_text())
    require(receipts["freeze"] == summary["freeze"] == frozen["digest"], "seal mismatch")
    require(set(receipts["parts"]) == set(COUNT), "missing part")
    verified = {}
    for part, count in COUNT.items():
        path = RESULTS / (part + ".json.gz")
        require(checksum(path.read_bytes()) == receipts["parts"][part]["sha256"], "ledger changed")
        records = unpack(path)
        require(len(records) == count, "missing histories")
        estimates = {}
        for i, record in enumerate(records):
            require(
                record["i"] == i and record["seal"] == frozen["digest"] and record["part"] == part,
                "bad checkpoint label",
            )
            validate(record, part, selection)
            for row in record["rows"]:
                if part == "migration":
                    prefix = "missing" if row["missing"] else "complete"
                elif part == "online":
                    prefix = "switching" if row["switching"] else "stable"
                else:
                    prefix = row["reader"]
                name = prefix + "/" + row["arm"]
                metric = row["token_f1"] if part in {"gallery", "locomo"} else row["utility"]
                estimates.setdefault(name, []).append(metric)
        stats = summary["parts"][part]
        require(estimates.keys() == stats["arms"].keys(), "summary missing arm")
        for arm, values in estimates.items():
            require(
                isclose(mean(values), stats["arms"][arm]["score"]["mean"], abs_tol=1e-12),
                "summary did not reproduce",
            )
        if part in {"gallery", "locomo"}:
            require(
                sum(rec["rows"][0]["n"] for rec in records)
                == {"gallery": 372, "locomo": 1174}[part],
                "unexpected public question count",
            )
        verified[part] = {
            "cases": len(records),
            "cells": sum(len(r["rows"]) for r in records),
            "matched_summaries": len(estimates),
        }
    training = unpack(TRAINING)
    coverage = Counter()
    for seed in SEEDS:
        service = training["service"][str(seed)]
        verify_rankings(service, models)
        require(
            service["selected"]["recursive"] == service["selected"]["fixed_proposer"],
            "recheck proposer null claim",
        )
        for i in range(1, 5):
            a = service["log"][f"all-{i}"]["info"]
            coverage.update(a["support"])
            require(not a["four_support"].get("outcome", 0), "receipt unexpectedly ablated")
            require(a["counts"]["replays"] == sum(a["support"].values()), "replay count")
    return {
        "seal": frozen["digest"],
        "verified": verified,
        "verified_score_rows": check_csv(summary),
        "additional_reindex_cases": check_reindex(frozen["digest"]),
        "retraining": check_retraining(frozen, models, training),
        "teacher_omissions": check_replay(frozen["digest"]),
        "extra_receipt_ablations": coverage["outcome"],
        "verified_ranking_distributions": 2 * 4 * len(SEEDS),
    }


if __name__ == "__main__":
    result = check()
    print(result)
    save(RESULTS / "verification.json", result)
