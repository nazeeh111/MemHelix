"""Compare structural bounds to a Cartesian oracle and an independent minimax tree."""

import random
import unittest
from dataclasses import replace
from itertools import product

from memhelix.evolution import Ballot, Manager, Rule
from memhelix.evolution.demo import demo
from memhelix.evolution.gates import table
from memhelix.strategy import advise, schedule
from study.tree import tree
from tests.evolution.test_gates import enumeration, minimax, query


class FeedbackBudgets(unittest.TestCase):
    def test_against_unpruned_oracle(self):
        rng = random.Random(8569)
        disputed = 0
        for i in range(160):
            labels = ("a", "b", "c")
            rule = Rule(((1, 0, 0), (0, 1, 0)), edits=2)
            rows = []
            for t in range(2):
                for j in range(5):
                    vals = tuple(rng.choice(labels) for _ in labels)
                    known = rng.choice(labels) if j <= 2 else None
                    excluded = None if j <= 2 else rng.choice([None, *labels])
                    rows.append(
                        Ballot(
                            f"{t}.{j}",
                            t,
                            "fit" if j < 2 else "gate",
                            rng.randrange(2),
                            vals,
                            known,
                            excluded,
                        )
                    )
            stats = table(rule, 2, rows)
            _, worlds = enumeration(rule, 2, rows)
            for q in (None, query(i % 2, ("a", "a", "b"))):
                result = schedule(stats, target=None if q is None else (q,))
                optimum = minimax(worlds, q)
                self.assertLessEqual(result.lower, optimum)
                self.assertGreaterEqual(result.upper, optimum)
                self.assertLessEqual(result.upper, result.fixed)
                if result.read_once:
                    self.assertTrue(result.exact)
                    self.assertEqual(result.degree, optimum)
                if result.exact:
                    self.assertEqual(result.lower, optimum)
                if result.ask:
                    disputed += 1
                    row = stats.rows[result.ask]
                    for y in (set(row.choices) | {"other"}) - {row.excluded}:
                        updated = stats.copy()
                        updated.replace(replace(row, known=y, excluded=None))
                        bound = schedule(updated, target=None if q is None else (q,))
                        self.assertLess(bound.upper, result.upper)
        self.assertGreater(disputed, 0)

    def test_separation_with_three_independent_judgments(self):
        from tests.evolution.test_coupling import contest

        stats, _, target = contest(
            [
                Ballot("left", 1, "gate", 0, ("a", "c", "c"), excluded="a"),
                Ballot("right", 1, "gate", 0, ("c", "b", "c"), excluded="b"),
            ]
        )
        result = schedule(stats, target=target)
        self.assertEqual(
            (result.fixed, result.lower, result.upper, result.ask), (3, 2, 2, "switch")
        )

    def test_threshold_gates_with_two_and_three_effective_replies(self):
        r = Rule(((1, 0),))
        for types in product(("a", "b", None), repeat=3):
            for baseline in (-2, -1, 0, 1, 2):
                votes = [Ballot("fit", 0, "fit", 0, ("a", "b"), "b")]
                votes.extend(
                    Ballot(f"j{i}", 0, "gate", 0, ("a", "b"), excluded=y)
                    for i, y in enumerate(types)
                )
                votes.extend(
                    Ballot(f"known{i}", 0, "gate", 0, ("a", "b"), "b" if baseline > 0 else "a")
                    for i in range(abs(baseline))
                )
                _, worlds = enumeration(r, 1, votes)
                report = schedule(table(r, 1, votes))
                self.assertEqual(report.upper, minimax(worlds, None))
                self.assertTrue(report.exact)
                self.assertIn(report.degree, (0, 3))

    def test_overlap_and_exact_cancellation(self):
        def fixture(fit, gates, target):
            rule = Rule(((0,) * len(target),), edits=1)
            rows = []
            for t, (example, validation) in enumerate(zip(fit, gates, strict=True)):
                rows.append(Ballot(f"fit-{t}", t, "fit", 0, tuple(example), known="1"))
                for name, values in validation.items():
                    rows.append(Ballot(name, t, "gate", 0, tuple(values), excluded="0"))
            q = query(0, tuple(target))
            _, worlds = enumeration(rule, len(fit), rows)
            stats = table(rule, len(fit), rows)
            return schedule(stats, target=(q,)), minimax(worlds, q)

        overlap, depth = fixture(["011", "001"], [{"s": "011"}, {"r": "001", "x": "011"}], "001")
        self.assertFalse(overlap.read_once)
        self.assertEqual(
            (overlap.fixed, overlap.pivotal, overlap.degree, overlap.lower, overlap.upper, depth),
            (3, 2, 3, 3, 3, 3),
        )
        # The children of s share an xr term, and it cancels. The condition
        # in the degree certificate must use strict greater-than.
        cancel, depth = fixture(
            ["0111", "0011", "0001"], [{"s": "0111"}, {"x": "0011"}, {"r": "1101"}], "0101"
        )
        self.assertFalse(cancel.exact)
        self.assertEqual(
            (cancel.fixed, cancel.degree, cancel.lower, cancel.upper, depth), (3, 2, 2, 3, 2)
        )

    def test_perfect_tree(self):
        for h in range(1, 5):
            stats, q = tree(h)
            budget = schedule(stats, target=q)
            self.assertTrue(budget.read_once)
            self.assertEqual(
                (budget.ask, budget.lower, budget.upper, budget.fixed), ("v1", h, h, 2**h - 1)
            )

    def test_live_request(self):
        with Manager() as m:
            for label, result in demo(m):
                if label == "Two possible histories":
                    plan = advise(m, "finish", scope="today")
                    self.assertEqual(plan.ask, result["audit"]["ask"])
                    self.assertTrue(plan.exact)
                if label == "Adjudicated result":
                    self.assertEqual(advise(m, "finish", scope="today").upper, 0)
                    break
