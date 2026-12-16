"""Verify additional public estimates directly from issued decisions and score counts."""

import unittest
from fractions import Fraction
from pathlib import Path

from memhelix.evolution.index import Index
from memhelix.evolution.weights import supervised
from study import seal
from study.data import SEEDS, N
from study.report import load
from study.streams import logging, withdrawals
from study.studio import orders, studio_history

ROOT = Path("evidence")


def keyed(name):
    rows = seal.unpack(ROOT / (name + ".json.gz"))["records"]
    unique = {tuple(r["key"]): r["cases"] for r in rows}
    if len(unique) != len(rows):
        raise ValueError("duplicate key")
    return unique


def apply_without_validation(table):
    # Independent Python implementation. Ignore all the validation records.
    weights = [list(w) for w in table.rule.prior]
    policy = [w.index(max(w)) for w in weights]
    path = ["".join(map(str, policy))]
    for epoch in range(len(table.counts)):
        for ballot in table.rows.values():
            if ballot.epoch == epoch and ballot.split == "fit":
                for arm, action in enumerate(ballot.choices):
                    if action == ballot.known:
                        weights[ballot.state][arm] += 4
        gains = []
        for i, w in enumerate(weights):
            arm = w.index(max(w))
            gain = w[arm] - w[policy[i]] - 1
            if gain > 0:
                gains.append((-gain, i, arm))
        for _, i, arm in sorted(gains)[:2]:
            policy[i] = arm
        path.append("".join(map(str, policy)))
    return path


class Followups(unittest.TestCase):
    def test_sequential_ablation_on_generated_queries(self):
        fitted = keyed("gate-primary-fit")
        tested = keyed("gate-primary-score")
        for profile in range(4):
            h = studio_history(profile, "adapt")
            extra, later, _ = orders(profile, "unseen", 40, offset=h.last)
            index = Index(extra)
            for seed in (SEEDS[0], SEEDS[-1]):
                key = ("studio", profile, seed)
                log, _ = logging(h, seed, supervised())
                log.retract(withdrawals(log, *key)["random"])
                expected = apply_without_validation(log.table)
                self.assertEqual(fitted[key][0]["always"], expected)
                # Later orders have disjoint scopes. No previous order is eligible.
                for name, path in [("always", expected), ("fresh", fitted[key][0]["validated"])]:
                    hits = 0
                    useful = 0
                    for t in later:
                        obs = index.observe(t.q)
                        choice = obs.choices[int(path[-1][obs.state])]
                        hits += choice == t.label
                        useful += bool(choice) and choice == t.label
                    archived = tested[key][0]["scores"][name]
                    self.assertEqual(archived["correct"], hits)
                    self.assertEqual(archived["useful"], useful)

    def test_unequal_returning_history_lengths(self):
        measured = {
            row["metric"]: row
            for row in load(ROOT, "gate")
            if (row["task"] == "dated" and row["schedule"] == "sequential")
        }
        results = keyed("gate-dated-score")
        accounts = []
        for cases in results.values():
            if not cases:
                continue
            a = sum(r["scores"]["fresh"]["correct"] for r in cases)
            b = sum(r["scores"]["always"]["correct"] for r in cases)
            denominator = sum(r["scores"]["fresh"]["n"] for r in cases)
            accounts.append(Fraction(a - b, denominator))
        weighted = sum(accounts) / len(accounts)
        r = measured["accuracy_gain"]
        self.assertLess(weighted, 0)
        self.assertGreater(int(r["pooled_count"]), 0)
        self.assertEqual(len(accounts), 719)
        self.assertAlmostEqual(float(weighted), float(r["rate"]), delta=5.1e-9)

    def test_every_aggregate_uses_the_correct_orders(self):
        rows = []
        for name in ("batch", "batch-orders"):
            rows.extend(seal.unpack(ROOT / (name + ".json.gz"))["records"])
        self.assertCountEqual([seal.key(r) for r in rows], seal.keys("adapt"))
        table = load(ROOT, "queue-orders")
        for label in ("extra", "all"):
            for task in (*N, "all"):
                metrics = {
                    r["metric"]: r
                    for r in table
                    if r["task"] == task and r["orders"] == label and r["intervention"] == "random"
                }
                selected = [
                    r["scenarios"]["random"]
                    for r in rows
                    if (task == "all" or task == r["task"])
                    and (label == "all" or r["seed"] != SEEDS[0])
                ]
                separate = sum(v["fixed"] for r in selected for v in r["requests"])
                joint = sum(r["queue"]["fixed"] for r in selected)
                upper = sum(r["queue"]["upper"] for r in selected)
                for key, count in (
                    ("duplicates", separate - joint),
                    ("minimum_saved", joint - upper),
                    ("joint", joint),
                    ("joint_upper", upper),
                ):
                    self.assertEqual(int(metrics[key]["total"]), count)
                    self.assertEqual(int(metrics[key]["denominator"]), len(selected))
                    self.assertAlmostEqual(
                        float(metrics[key]["mean"]), count / len(selected), delta=5.1e-9
                    )
                solo = [v for r in selected for v in r["requests"]]
                self.assertEqual(
                    int(metrics["requests_with_first"]["total"]),
                    sum(v["lower"] == v["upper"] for v in solo),
                )
                self.assertEqual(int(metrics["requests_with_first"]["denominator"]), len(solo))
