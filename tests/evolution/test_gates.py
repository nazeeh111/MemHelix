"""Tiny independent oracles for reachable policies, witnesses and adaptive audit depth."""

import itertools
import random
import unittest
from dataclasses import replace
from functools import lru_cache

from memhelix.evolution.audit import answers, next_audit, outcomes, plan
from memhelix.evolution.coupling import Dependence
from memhelix.evolution.gates import Ballot, Rule, table
from memhelix.evolution.index import Observation, Question


def gold(rule, rounds, votes, world):
    # No Tables, bounds, reachability, NumPy nor Rule.propose.
    weights = [list(row) for row in rule.prior]

    def best(row):
        return max(range(len(row)), key=row.__getitem__)

    policy = list(map(best, weights))
    for epoch in range(rounds):
        for v in votes:
            if v.epoch == epoch and v.split == "fit":
                for k, y in enumerate(v.choices):
                    weights[v.state][k] += rule.scale * (y == v.known)
        opt = list(map(best, weights))
        gain = [w[a] - w[b] - rule.cost for w, a, b in zip(weights, opt, policy)]
        candidate = list(policy)
        for s in sorted(range(len(opt)), key=gain.__getitem__, reverse=True)[: rule.edits]:
            if gain[s] > 0:
                candidate[s] = opt[s]
        delta = 0
        for v in votes:
            if v.epoch == epoch and v.split == "gate":
                y = v.known if v.known is not None else world[v.uid]
                delta += (v.choices[candidate[v.state]] == y) - (v.choices[policy[v.state]] == y)
        if delta > 0:
            policy = candidate
    return tuple(policy)


def enumeration(rule, rounds, votes):
    variables = [v for v in votes if v.known is None]
    classes = [(set(v.choices) | {"outsider"}) - {v.excluded} for v in variables]
    uuids = tuple(v.uid for v in variables)
    worlds = {
        w: gold(rule, rounds, votes, dict(zip(uuids, w))) for w in itertools.product(*classes)
    }
    return uuids, worlds


def minimax(worlds, target):
    """Unpruned game tree over the full Cartesian product."""

    @lru_cache(None)
    def search(live):
        result = {worlds[w] for w in live}
        if target:
            result = {target.choices[p[target.state]] for p in result}
        if len(result) == 1:
            return 0
        sizes = []
        for j in range(len(live[0])):
            group = {w[j] for w in live}
            if len(group) >= 2:
                sizes.append(
                    1 + max(search(tuple(w for w in live if w[j] == val)) for val in group)
                )
        return min(sizes)

    return search(tuple(worlds))


def query(state, choices):
    return Observation(Question("ask", 999, "now"), (), choices, (), state)


class Certain(unittest.TestCase):
    def test_exhaustive_world_equality(self):
        rng = random.Random(79)
        classes = ("red", "blue", "")
        cases = set()
        for i in range(120):
            rule = Rule(((1, 0, 0), (0, 1, 0)), edits=1 + i % 2)
            rows = []
            for j in range(3):
                for k in range(4):
                    state = rng.randrange(2)
                    choices = tuple(rng.sample(classes, 3))
                    known, excluded = rng.choice(classes), None
                    if k == 3:
                        known, excluded = None, rng.choice((*classes, None))
                    rows.append(
                        Ballot(
                            f"{j}-{k}",
                            j,
                            "fit" if k < 2 else "gate",
                            state,
                            choices,
                            known,
                            excluded,
                        )
                    )
            stats = table(rule, 3, rows)
            for t in (0, 1, 2, 3):
                uuids, worlds = enumeration(rule, t, rows)
                reach = stats.solve(t)
                self.assertEqual(set(reach.final), set(worlds.values()))
                for p in reach.final:
                    sample = reach.completion(p, rows)
                    for v in rows:
                        if v.uid in sample:
                            self.assertNotEqual(sample[v.uid], v.excluded)
                    self.assertEqual(gold(rule, t, rows, sample), p)
            cases.add(len(reach.final))
            for q in (None, query(i % 2, ("x", "x", "y"))):
                target = None if q is None else (q,)
                result = plan(stats, target=target, max_nodes=4096)
                proof = Dependence(stats, reach, target)
                required = set()
                for j, uid in enumerate(uuids):
                    by_context = {}
                    for values, p in worlds.items():
                        key = values[:j] + values[j + 1 :]
                        prediction = q.choices[p[q.state]] if q else p
                        if by_context.setdefault(key, prediction) != prediction:
                            required.add(uid)
                self.assertEqual(proof.fixed, required)
                self.assertLessEqual(len(proof.pivotal), minimax(worlds, q))
                for uid in proof.fixed:
                    (a, left), (b, right) = proof.witness(uid)
                    self.assertEqual({k for k in left if left[k] != right[k]}, {uid})
                    self.assertEqual(a, gold(rule, 3, rows, left))
                    self.assertEqual(b, gold(rule, 3, rows, right))
                    self.assertNotEqual(a, b)
                    if q:
                        self.assertNotEqual(q.choices[a[q.state]], q.choices[b[q.state]])
                self.assertTrue(result.exact)
                self.assertEqual(result.worst, minimax(worlds, q))
                if result.ask:
                    self.assertIn(result.ask, answers(stats, reach, target))
            for method in ("uniform", "disagreement", "margin", "recent", "terminal", "one_step"):
                uid = next_audit(stats, method=method)
                self.assertEqual(uid is None, len(reach.final) == 1)
                if uid:
                    self.assertIsNone(stats.rows[uid].known)
            self.assertEqual(stats.solve(), reach)
        self.assertTrue({1, 2, 3}.issubset(cases), cases)

    def test_only_decide_pending_answer(self):
        rule = Rule(((1, 0), (1, 0)))
        rows = [
            Ballot("fit", 0, "fit", 0, ("a", "b"), "b"),
            Ballot("g1", 0, "gate", 0, ("a", "b"), excluded="a"),
            Ballot("g2", 0, "gate", 0, ("a", "b"), excluded="a"),
        ]
        stats = table(rule, 1, rows)
        self.assertEqual(stats.solve().final, ((0, 0), (1, 0)))
        self.assertEqual(plan(stats).worst, 2)
        self.assertEqual(plan(stats, target=[query(1, ("a", "b"))]).worst, 0)
        self.assertEqual(plan(stats, target=[query(0, ("x", "x"))]).worst, 0)
        self.assertTrue(plan(stats, max_nodes=1).exact)  # both rows individually pivotal
        self.assertEqual(plan(stats, max_nodes=1).worst, 2)
        stats.replace(replace(rows[1], excluded=None, known="b"))
        self.assertEqual(stats.solve().final, ((1, 0),))
        self.assertEqual(outcomes(stats.solve(), [query(0, ("x", "y"))]), {("y",)})

    def test_critical_ties_and_identifiers(self):
        rule = Rule(((1, 0),))
        f = Ballot("fit", 0, "fit", 0, ("a", "b"), "b")
        a = Ballot("judge", 0, "gate", 0, ("a", "b"), "a")
        b = replace(a, uid="b", known="b")
        stats = table(rule, 2, (f, a, b))
        self.assertEqual(stats.solve().layers[0][0].result, "reject")
        self.assertEqual(stats.solve().final, ((0,),))
        with self.assertRaises(ValueError):
            stats.add(replace(a, epoch=1))
        with self.assertRaises(ValueError):
            stats.replace(replace(a, epoch=1))
        with self.assertRaises(OverflowError):
            stats.solve(max_nodes=1)
        with self.assertRaises(ValueError):
            table(rule, 2, [replace(a, choices=("a",))])
        with self.assertRaises(ValueError):
            replace(f, known=None)
        self.assertEqual(stats.solve().final, ((0,),))

    def test_missed_comparator_never_strictly_promotes_without_identification(self):
        rule = Rule(((1, 0),))
        votes = [Ballot("fit", 0, "fit", 0, ("a", "b"), "b")]
        for i in range(8):
            votes.append(Ballot(str(i), 0, "gate", 0, ("a", "b"), excluded="a"))
        edge = table(rule, 1, votes).solve().layers[0][0]
        self.assertEqual((edge.low, edge.high, edge.result), (0, 8, "unknown"))
        # A single known outcome suffices when all other comparisons exclude the parent.
        votes.append(Ballot("confirmed", 0, "gate", 0, ("a", "b"), "b"))
        edge = table(rule, 1, votes).solve().layers[0][0]
        self.assertEqual((edge.low, edge.high, edge.result), (1, 9, "promote"))
