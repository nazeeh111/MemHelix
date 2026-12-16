"""Compare canonical reduction to truth tables, product replay and direct re-training."""

import itertools
import random
import unittest
from dataclasses import replace

from memhelix.canonical import Questionnaire, Threshold, inspect_questions
from memhelix.evolution import Manager
from memhelix.evolution.coupling import Dependence, project
from memhelix.evolution.gates import Ballot, Rule, table
from study.tree import tree
from tests.evolution.test_coupling import contest
from tests.evolution.test_gates import query


def completed(stats, world):
    check = stats.copy()
    assert set(world) == {v.uid for v in stats.rows.values() if v.split == "gate"}
    for k, y in world.items():
        v = check.rows[k]
        assert v.known in (None, y) and y != v.excluded
        check.replace(replace(v, known=y, excluded=None))
    (policy,) = check.solve().final
    return policy


def truth_tables(n=3):
    """Enumeration independent of thresholds' implementation."""
    alphabet = range(3)
    scores = [
        row
        for row in itertools.product(alphabet, repeat=3)
        if set(row) == set(range(max(row) + 1))
    ]
    choices = list(itertools.product(alphabet, repeat=n))
    encodings, functions = {}, {}
    count = 0
    for rows in itertools.product(scores, repeat=n):
        sums = [sum(r[j] for r, j in zip(rows, x, strict=True)) for x in choices]
        for k in range(1, max(sums) + 1):
            t = Threshold.reduce(rows, k)
            expected = tuple(s >= k for s in sums)
            if (
                encodings.setdefault(expected, t) != t
                or functions.setdefault(t, expected) != expected
            ):
                raise AssertionError("not a canonical encoding")
            if any(t.accepts(x) != y for x, y in zip(choices, expected, strict=True)):
                raise AssertionError("inaccurate reduction")
            for i, row in enumerate(t.ranks):
                if max(row):
                    a, b = t.pivotal(i)
                    if sum(j != k for j, k in zip(a, b, strict=True)) != 1 or a[i] == b[i]:
                        raise AssertionError("invalid local witness")
            count += 1
    return count, list(functions)


def trials(n=120):
    rng = random.Random(44732)
    actions = ("", "red", "teal", "_other_", "_other__", "none")
    for run in range(n):
        states = rng.randint(1, 3)
        arms = rng.randint(2, 5)
        rounds = rng.randint(1, 5)
        prior = tuple(tuple(rng.randint(0, 3) for _ in range(arms)) for _ in range(states))
        records = []
        for i in range(rounds):
            for split in ("fit", "gate"):
                for j in range(rng.randint(1, 4)):
                    choices = tuple(rng.choice(actions) for k in range(arms))
                    y = rng.choice(choices)
                    known = split == "fit" or rng.random() < 0.2
                    excluded = None if known or rng.random() < 0.25 else rng.choice(actions)
                    records.append(
                        Ballot(
                            f"{i}-{split}-{j}",
                            i,
                            split,
                            rng.randrange(states),
                            choices,
                            y if known else None,
                            excluded,
                        )
                    )
        answer = tuple(
            query(s, tuple(rng.choice(actions) for _ in range(arms))) for s in range(states)
        )
        target = (None, answer, answer[:1], ())[run % 4]
        yield table(Rule(prior), rounds, records), target


def crosscheck(stats, target, all_pairs=True):
    proof = Questionnaire(stats, target=target)
    paired = Dependence(stats, proof.reach, target)
    if proof.fixed != paired.fixed:
        raise AssertionError("wrong essential set")
    pairs = 0
    if all_pairs:
        for i, ids in enumerate(proof.ids):
            for p, q in itertools.combinations(ids, 2):
                if proof.different(i, p, q) != paired.separate(i, p, q):
                    raise AssertionError("different suffix equality")
                pairs += 1
    for k in proof.fixed:
        (p, a), (q, b) = proof.witness(k)
        if {x for x in a if a[x] != b[x]} != {k}:
            raise AssertionError("more than one change")
        if (completed(stats, a), completed(stats, b)) != (p, q):
            raise AssertionError("unrealizable histories")
        if project(p, target) == project(q, target):
            raise AssertionError("same answer")
    return pairs, len(proof.fixed)


class Canonical(unittest.TestCase):
    def test_exhaustive_score_equalities(self):
        count, gates = truth_tables(2)
        self.assertGreater(count, len(gates))
        for g, h in itertools.combinations(gates, 2):
            x = g.separate(h)
            self.assertNotEqual(g.accepts(x), h.accepts(x))
        for bad, k in [(((0, 2),), 1), (((1, 2),), 1), (((0, 1),), 2)]:
            with self.assertRaises(ValueError):
                Threshold.reduce(bad, k)

    def test_complement_and_clipping(self):
        self.assertEqual(Threshold.reduce(((0, 1, 2),), 2), Threshold.reduce(((0, 0, 1),), 1))
        self.assertEqual(Threshold.reduce(((0, 1, 2),), 1), Threshold.reduce(((0, 1, 1),), 1))
        a = Threshold.reduce(((0, 1, 2), (-1, 0, 1)), 1)
        b = Threshold.reduce(((0, -1, -2), (1, 0, -1)), 0)
        for x in itertools.product(range(3), repeat=2):
            self.assertNotEqual(a.accepts(x), b.accepts(x))

    def test_product_replay_and_paired_worlds(self):
        cases, essential = 0, 0
        for stats, target in trials():
            compared, witnesses = crosscheck(stats, target)
            cases += compared
            essential += witnesses
        self.assertGreater(cases, 100)
        self.assertGreater(essential, 50)

    def test_identical_marginals(self):
        for values, essential in [(("a", "a", "c"), False), (("a", "b", "c"), True)]:
            stats, r, target = contest(
                (
                    Ballot("known", 1, "gate", 0, ("a", "a", "c"), known="c"),
                    Ballot("last", 1, "gate", 0, values, excluded="d"),
                )
            )
            self.assertEqual(
                "switch" in Questionnaire(stats, target=iter(target)).fixed, essential
            )
            crosscheck(stats, target)
            self.assertFalse(Questionnaire(stats, target=target, cutoff=1).fixed)
            self.assertFalse(Questionnaire(stats, target=target, cutoff=0).fixed)

    def test_long_chain_and_tree(self):
        stats, target = tree(4)
        crosscheck(stats, target)
        with self.assertRaises(ValueError):
            Questionnaire(stats, target=target).witness("not-a-judgment")
        long = table(
            Rule(((2**80, 2**80 - 1),)),
            1100,
            [
                Ballot("a", 0, "fit", 0, ("a", "b"), "b"),
                Ballot("b", 0, "gate", 0, ("a", "b"), excluded="a"),
            ],
        )
        self.assertEqual(Questionnaire(long).fixed, {"b"})
        self.assertEqual(len(Questionnaire(long).witness("b")), 2)

    def test_unmatched_class_in_wide_prefix(self):
        class Label(str):
            calls = 0
            __hash__ = str.__hash__

            def __eq__(self, other):
                Label.calls += 1
                return super().__eq__(other)

        for k in (32, 64, 128):
            choices = ("no", "yes") + tuple(Label("_other_" + "_" * i) for i in range(k))
            rule = Rule(((1, 0) + (0,) * k,))
            stats = table(
                rule,
                2,
                [
                    Ballot("fit", 0, "fit", 0, choices, known="yes"),
                    Ballot("prefix", 0, "gate", 0, choices, excluded="no"),
                    Ballot("pivot", 1, "gate", 0, choices, excluded="no"),
                ],
            )
            proof = Questionnaire(stats)
            Label.calls = 0
            a, b = proof.witness("pivot")
            self.assertLess(Label.calls, 8)
            self.assertEqual(a[1]["prefix"], "_other_" + "_" * k)
            self.assertEqual(completed(stats, a[1]), a[0])
            self.assertEqual(completed(stats, b[1]), b[0])

    def test_conjunction_visits_exactly_one_residual_margin_per_judgment(self):
        from study.diagrams import compile_ordered

        for n in [2, 8, 128]:
            rows = [Ballot("fit", 0, "fit", 0, ("a", "b"), known="b")]
            rows.extend(Ballot(f"v{i}", 0, "gate", 0, ("a", "b")) for i in range(n))
            rows.extend(Ballot(f"k{i}", 0, "gate", 0, ("a", "b"), known="a") for i in range(n - 1))
            stats = table(Rule(((1, 0),)), 1, rows)
            diagram = compile_ordered(stats, stats.solve())
            self.assertEqual((diagram.cells, diagram.internal), (n, n))
            self.assertEqual(Questionnaire(stats).fixed, diagram.fixed)

    def test_live_replay_and_rollback(self):
        with Manager() as m:
            a = m.add("document", b"cedar crest hub town atlas green", value="green")
            m.add("document", b"crest cedar red", value="red")
            q = m.issue("cedar crest", split="fit")
            m.deliver(q["uid"], label="green")
            q = m.issue("cedar crest", split="gate")
            m.deliver(q["uid"], success=False)
            m.seal()
            check = inspect_questions(m, "cedar crest", uid=q["uid"])
            self.assertEqual(check["fixed"], [q["uid"]])
            self.assertEqual({v["value"] for v in check["hypothetical"]}, {"green", "red"})
            m.rollback(0)
            self.assertEqual(inspect_questions(m, "cedar crest")["fixed"], [])
            m.rollback(1)
            self.assertEqual(check, inspect_questions(m, "cedar crest", uid=q["uid"]))
            m.withdraw(a)
            self.assertEqual(inspect_questions(m, "cedar crest")["fixed"], [])
            self.assertTrue(m.validate())
