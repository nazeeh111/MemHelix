"""Small separating examples for common feedback and adaptive questioning."""

import unittest

from memhelix.evolution.audit import plan, priorities
from memhelix.evolution.coupling import Dependence
from memhelix.evolution.gates import Ballot, Rule, table
from tests.evolution.test_gates import query


def contest(later):
    # A miss on "switch" can leave policy A or promote B. Either proposes C next.
    votes = [
        Ballot("fit-0", 0, "fit", 0, ("x", "y", "z"), "y"),
        Ballot("switch", 0, "gate", 0, ("x", "y", "z"), excluded="x"),
    ]
    votes.extend(Ballot(f"fit-1-{i}", 1, "fit", 0, ("a", "b", "c"), "c") for i in range(2))
    votes.extend(later)
    t = table(Rule(((1, 0, 0),)), 2, votes)
    target = (query(0, ("earlier", "earlier", "revised")),)
    return t, t.solve(), target


class Coupled(unittest.TestCase):
    def test_identical_marginal_sets_opposite_dependencies(self):
        for actions, necessary in [(("a", "b", "c"), True), (("a", "a", "c"), False)]:
            t, r, q = contest(
                (
                    Ballot("known", 1, "gate", 0, ("a", "a", "c"), known="c"),
                    Ballot("fork", 1, "gate", 0, actions, excluded="d"),
                )
            )
            self.assertEqual(r.final, ((0,), (1,), (2,)))
            self.assertEqual(set(priorities(t, r, "disagreement", q)), {"fork", "switch"})
            self.assertNotIn("switch", priorities(t, r, "terminal", q))
            proof = Dependence(t, r, q)
            self.assertEqual("switch" in proof.fixed, necessary)
            if necessary:
                (a, w), (b, v) = proof.witness("switch")
                self.assertNotEqual(q[0].choices[a[0]], q[0].choices[b[0]])
                self.assertEqual(w["fork"], v["fork"])
                self.assertNotEqual(w["switch"], v["switch"])
            else:
                with self.assertRaises(ValueError):
                    proof.witness("switch")

    def test_three_fixed_judgments_two_adaptive(self):
        t, r, q = contest(
            (
                Ballot("left", 1, "gate", 0, ("a", "c", "c"), excluded="a"),
                Ballot("right", 1, "gate", 0, ("c", "b", "c"), excluded="b"),
            )
        )
        self.assertEqual(Dependence(t, r, q).fixed, {"left", "right", "switch"})
        p = plan(t, target=q)
        self.assertTrue(p.exact)
        self.assertEqual((p.ask, p.worst, p.relevant), ("switch", 2, 3))
        capped = plan(t, target=q, max_nodes=1)
        self.assertFalse(capped.exact)
        self.assertLessEqual(capped.lower, p.worst)
        self.assertEqual(capped.worst, 3)
        with self.assertRaises(OverflowError):
            Dependence(t, r, q, pair_limit=0)

    def test_wide_logits_and_long_schedules(self):
        rule = Rule(((2**63 - 2, 2**63 - 3),))
        rows = [
            Ballot("fit", 0, "fit", 0, ("a", "b"), known="b"),
            Ballot("judge", 0, "gate", 0, ("a", "b"), excluded="a"),
        ]
        t = table(rule, 1100, rows)
        r = t.solve()
        self.assertEqual(r.final, ((0,), (1,)))
        self.assertEqual(Dependence(t, r).fixed, {"judge"})
        self.assertEqual(plan(t).worst, 1)
        self.assertEqual(plan(table(rule, 1100, [])).worst, 0)
        big = Rule(((2**120, -(2**120)),), scale=2**128)
        self.assertEqual(table(big, 1, rows).solve().final, ((0,), (1,)))

    def test_one_shot_target(self):
        rows = [
            Ballot("fit", 0, "fit", 0, ("a", "b"), known="b"),
            Ballot("judge", 0, "gate", 0, ("a", "b"), excluded="a"),
        ]
        t = table(Rule(((1, 0),)), 1, rows)
        self.assertEqual(plan(t, target=iter([query(0, ("x", "y"))])).worst, 1)
        self.assertEqual(Dependence(t, t.solve(), iter([query(0, ("x", "y"))])).fixed, {"judge"})

    def test_exponential_frontier_and_limit(self):
        states = 6
        rows = []
        for i in range(states):
            rows.extend(
                (
                    Ballot(f"train{i}", i, "fit", i, ("a", "b"), known="b"),
                    Ballot(f"judge{i}", i, "gate", i, ("a", "b"), excluded="a"),
                )
            )
            if i:
                rows.append(Ballot(f"stop{i}", i, "fit", i - 1, ("a", "b"), known="a"))
        t = table(Rule(((1, 0),) * states, edits=1), states, rows)
        self.assertEqual(len(t.solve().final), 2**states)
        with self.assertRaises(OverflowError):
            t.solve(max_nodes=32)
