"""Recompute signed counts by Laurent polynomial products and exercise extraction."""

import json
import random
import unittest
from collections import defaultdict
from pathlib import Path

from memhelix.evolution.gates import table
from memhelix.evolution.weights import supervised
from study import cubes, parity
from study.streams import logging, withdrawals
from study.studio import studio_history
from tests.evolution.test_gates import enumeration, query
from tests.test_spectrum import exhaustive, generated, three_bits


def signed_weights(stages, start):
    # Independent of bit enumeration. Pairs of even/odd counts are never stored.
    current = {start: 1}
    for layer in stages:
        following = defaultdict(int)
        for parent, weight in current.items():
            child, offset, steps = layer[parent]
            terms = {offset: 1}
            # Coefficient of z^m in z^offset times the product of (1-z^step).
            for step in steps:
                after = defaultdict(int)
                for power, coeff in terms.items():
                    after[power] += coeff
                    after[power + step] -= coeff
                terms = after
            for margin, coeff in terms.items():
                if coeff:
                    following[child if margin > 0 else parent] += weight * coeff
        current = following
    return current


class Restrictions(unittest.TestCase):
    def test_all_recorded_parity_imbalances(self):
        cases = json.loads(Path("evidence/restrictions.json").read_bytes())["cases"]
        self.assertEqual(len(cases), 11)
        self.assertEqual(sum(len(v["targets"]) for v in cases), 36)
        for case in cases:
            signed = signed_weights(case["stages"], case["start"])
            for projection in case["targets"].values():
                computed = defaultdict(int)
                for policy, label in projection["partition"].items():
                    computed[label] += signed.get(policy, 0)
                direct = sorted(a - b for a, b in projection["counts"])
                self.assertEqual(sorted(computed.values()), direct)
                self.assertTrue(any(direct))

    def test_restrict_arbitrary_small_finite_domains(self):
        rng = random.Random(7207)
        count = 0
        for i in range(36):
            rule, rounds, ballots = generated(rng, i)
            stats = table(rule, rounds, ballots)
            _, worlds = enumeration(rule, rounds, ballots)
            view = query(i % 2, ("a", "b", "a"))
            for target in (None, (view,)):
                labels = {
                    x: (p if target is None else view.choices[p[view.state]])
                    for x, p in worlds.items()
                }
                d = len(exhaustive(labels)) - 1
                axes = cubes.restrict(stats, target, d)
                self.assertEqual(len(axes), d)
                if d:
                    counts = parity.tally(parity.evaluate(stats, axes), target)
                    self.assertTrue(any(a != b for a, b in counts))
                    count += 1
        self.assertGreater(count, 5)

    def test_restriction_can_be_shorter_than_the_optimal_tree(self):
        rule, t, rows, q = three_bits(False)
        stats = table(rule, t, rows)
        binary = cubes.restrict(stats, (q,), 2)
        self.assertEqual(len(binary), 2)
        split = parity.tally(parity.evaluate(stats, binary), (q,))
        self.assertTrue(any(a != b for a, b in split))

    def test_path_cancellation_needs_different_pairs(self):
        h = studio_history(2, "adapt")
        log, _ = logging(h, 71, supervised())
        log.retract(withdrawals(log, h.task, h.index, 71)["random"])
        path = parity.candidate(log.table)
        result = cubes.record(log.table, (), path, {"controller": 25}, ["studio", 2, 71, "random"])
        self.assertEqual(len(path), 25)
        self.assertTrue(all(a == b for a, b in result["targets"]["controller"]["counts"]))
        recorded = json.loads(Path("evidence/restrictions.json").read_bytes())["cases"]
        example = next(x for x in recorded if x["key"] == result["key"])
        labels = {k: 25 for k in example["targets"]}
        self.assertEqual(example["method"], "degree")
        self.assertEqual(cubes.construct(h, 71, "random", labels), example)
