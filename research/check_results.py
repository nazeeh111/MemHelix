"""Verify completeness, denominators, pairing, costs and hashes independently of plotting."""

from __future__ import annotations

import json
from collections import Counter
from math import isclose
from statistics import mean

from memhelix.media import checksum

from .contract import SEEDS
from .freeze import COUNT, RESULTS, TRAINING, unpack, verify
from .prepare import save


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
                all(isclose(v, archived[k], rel_tol=1e-10, abs_tol=1e-12)
                    for k, v in scores.items()),
                "ranking probabilities changed",
            )
            require(info["head_updates"] == 8 and info["updates"] == 10, "training budget")
            require(info["accepted"] == (i == 1), "recheck shared-first acceptance")
            require(i != 1 or edit == "concepts", "recheck first choice")
            attempted.append(edit)
            if info["accepted"]:
                parent = record["key"]
        require(parent == service["selected"][method], "retained ranker mismatch")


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
        "extra_receipt_ablations": coverage["outcome"],
        "verified_ranking_distributions": 2 * 4 * len(SEEDS),
    }


if __name__ == "__main__":
    result = check()
    print(result)
    save(RESULTS / "verification.json", result)
