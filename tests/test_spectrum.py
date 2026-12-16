"""Compare signed pair propagation with a positive, exhaustive subset calculation."""

import random
import unittest
from collections import Counter
from math import comb, prod

from memhelix.canonical import Questionnaire
from memhelix.evolution import Ballot, Manager, Rule
from memhelix.evolution.demo import demo
from memhelix.evolution.gates import table
from memhelix.spectrum import budget, queue_budget, spectrum
from study.tree import tree
from tests.evolution.test_gates import enumeration, minimax, query


def exhaustive(worlds):
    """Condition on which coordinates get copied and count equal outputs."""
    m = len(next(iter(worlds)))
    sizes = [len({w[i] for w in worlds}) for i in range(m)]
    by_degree = [0] * (m + 1)
    for mask in range(1 << m):
        shared = [i for i in range(m) if mask & 1 << i]
        u = Counter((tuple(w[j] for j in shared), val) for w, val in worlds.items())
        agreements = sum(x**2 for x in u.values()) * prod(sizes[j] for j in shared)
        # Expand z^k * (1-z)^(m-k) in integer arithmetic.
        k = len(shared)
        for i in range(m - k + 1):
            by_degree[k + i] += (-1) ** i * comb(m - k, i) * agreements
    while by_degree[-1] == 0:
        by_degree.pop()
    return by_degree


def generated(rng, i):
    labels = ("a", "b", "")
    rule = Rule(((1, 0, 0), (0, 1, 0)), edits=1 + i % 2)
    rounds = 2 + i % 3
    rows = []
    for t in range(rounds):
        for j in range(4 + int(rounds == 2)):
            state = rng.randrange(2)
            values = tuple(rng.sample(labels, 3)) if i % 2 else tuple(rng.choices(labels, k=3))
            known = rng.choice(labels) if j < 3 else None
            excluded = None if j < 3 else rng.choice([None, *labels])
            rows.append(
                Ballot(f"{t}.{j}", t, "fit" if j < 2 else "gate", state, values, known, excluded)
            )
    return rule, rounds, rows


def three_bits(majority):
    """Store two copies of three bits, then test one or two known thresholds."""
    rule = Rule(((0, 0, 0),) * 7, edits=4)
    rows = []

    def reward(t, state, arm):
        predictions = tuple("1" if i == arm else "0" for i in range(3))
        rows.append(Ballot(str(len(rows)), t, "fit", state, predictions, "1"))

    def validate(t, state, choices):
        rows.append(Ballot(str(len(rows)), t, "gate", state, tuple(choices), "1"))

    for i in range(3):
        for state in (i, i + 3):
            reward(i, state, 1)
            reward(i + 1, state, 0)  # tie the first two logits, leaving the stored bit in place
        rows.append(Ballot("x" + str(i), i, "gate", i, tuple("010"), excluded="0"))
    for i in range(3):
        for _ in range(2):
            reward(3, i, 2)
        validate(3, i, "101")  # gain one for a stored one
    reward(3, 6, 1)
    if majority:
        validate(3, 6, "100")  # require at least two ones
    else:
        # A second comparison switches the answer back for three ones.
        for i in range(3, 6):
            for _ in range(2):
                reward(4, i, 2)
            validate(4, i, "101")
        for _ in range(2):
            reward(4, 6, 2)
            validate(4, 6, "110")
        # Prevent the first group from proposing another update if rejected.
        for i in range(3):
            reward(4, i, 0)
            reward(4, i, 1)
    rounds = 4 if majority else 5
    return rule, rounds, rows, query(6, tuple("010"))


class VerificationCost(unittest.TestCase):
    def test_majority_and_not_all_equal_are_executable(self):
        for majority in (False, True):
            rule, rounds, rows, q = three_bits(majority)
            _, worlds = enumeration(rule, rounds, rows)
            self.assertEqual(len(worlds), 8)
            for w, p in worlds.items():
                expected = w.count("1") >= 2 if majority else w.count("1") in (1, 2)
                self.assertEqual(q.choices[p[6]], str(int(expected)))
            self.assertEqual(minimax(worlds, q), 3)
            decision = budget(table(rule, rounds, rows), target=(q,))
            self.assertEqual(decision.degree, 3 if majority else 2)
            self.assertEqual((decision.lower, decision.upper), (3, 3))
            if majority:
                self.assertEqual(decision.structural_lower, 2)
            else:
                self.assertEqual(decision.structural_lower, 3)

    def test_exhaustive_completion_counts_and_minimax(self):
        rng = random.Random(4911)
        changing = 0
        for i in range(72):
            rule, rounds, rows = generated(rng, i)
            stats = table(rule, rounds, rows)
            _, worlds = enumeration(rule, rounds, rows)
            a, b = query(0, ("", "a", "a")), query(1, ("b", "", "b"))
            for target in [None, (a,), (a, b)]:
                expected = {
                    w: p if target is None else tuple(q.choices[p[q.state]] for q in target)
                    for w, p in worlds.items()
                }
                truth = exhaustive(expected)
                result = spectrum(Questionnaire(stats, target=target))
                self.assertEqual(
                    [x * result.denominator for x in truth],
                    [x * len(worlds) ** 2 for x in result.weights],
                )
                optimum = minimax(expected, None)
                price = budget(stats, target=target)
                self.assertEqual(price.degree, result.degree)
                self.assertLessEqual(price.degree, price.lower)
                self.assertLessEqual(price.lower, optimum)
                self.assertLessEqual(optimum, price.upper)
                self.assertLessEqual(price.upper, price.structural_upper)
                self.assertEqual(bool(price.ask), optimum > 0)
                changing += bool(optimum)
        self.assertGreater(changing, 20)

    def test_cancellation_and_one_question_lookahead(self):
        # Compute r when x=1 and s otherwise. The first gate is s, but ask x first.
        rule = Rule(((0,) * 4,), edits=1)
        rows = []
        for t, (example, uid, values) in enumerate(
            [("0111", "s", "0111"), ("0011", "x", "0011"), ("0001", "r", "1101")]
        ):
            rows.extend(
                [
                    Ballot(f"fit-{t}", t, "fit", 0, tuple(example), "1"),
                    Ballot(uid, t, "gate", 0, tuple(values), excluded="0"),
                ]
            )
        stats = table(rule, 3, rows)
        target = (query(0, tuple("0101")),)
        base = budget(stats, target=target, max_replies=0)
        self.assertEqual((base.lower, base.upper, base.degree, base.capped), (2, 3, 2, True))
        improved = budget(stats, target=target)
        self.assertEqual(
            (improved.lower, improved.upper, improved.ask, improved.cases), (2, 2, "x", 6)
        )
        self.assertEqual(spectrum(Questionnaire(stats, target=target)).weights, (32, 16, 16))

    def test_arithmetic_capacity_never_invents_an_exact_cost(self):
        stats, target = tree(4)
        graph = Questionnaire(stats, target=target)
        for options in ({"max_bits": 10}, {"max_transitions": 20}, {"max_cells": 3}):
            with self.assertRaises(OverflowError):
                spectrum(graph, **options)
            result = budget(stats, target=target, **options)
            self.assertIsNone(result.degree)
            self.assertTrue(result.capped)
            self.assertEqual((result.fixed, result.lower, result.upper), (15, 4, 4))
        self.assertEqual(spectrum(graph).degree, 4)
        self.assertEqual(budget(stats, target=(), cutoff=0).upper, 0)

    def test_service_batch_is_atomic_and_shares_one_question(self):
        with Manager() as m:
            for label, result in demo(m):
                if label == "Two possible histories":
                    old = m.inspect()
                    queue = [("finish", "today"), ("finish", "review"), ("finish", "today")]
                    price = queue_budget(m, queue)
                    self.assertEqual(price.ask, result["audit"]["ask"])
                    self.assertTrue(price.exact)
                    self.assertEqual((price.fixed, price.lower, price.degree), (1, 1, 1))
                    self.assertEqual(queue_budget(m, []).upper, 0)
                    self.assertEqual(queue_budget(m, (p for p in queue)), price)
                    for malformed in (["ab"], [{"a": 1, "b": 2}], [("a",)]):
                        with self.assertRaises(ValueError):
                            queue_budget(m, malformed)
                    self.assertEqual(old, m.inspect())
                if label == "Adjudicated result":
                    self.assertEqual(queue_budget(m, queue).upper, 0)
                    break
