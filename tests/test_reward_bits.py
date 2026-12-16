import itertools
import random
import unittest
from dataclasses import replace

from memhelix.evolution import Ballot, Rule
from memhelix.evolution.gates import table
from memhelix.reward_bits import BinaryReplay, Feedback


class IndependentRewards(unittest.TestCase):
    def test_one_success_does_not_imply_its_competitor_failed(self):
        rule = Rule(((1, 0),))
        actions = ("a", "b")
        fit = Feedback("fit", 0, "fit", 0, actions, (("a", False), ("b", True)))
        hit = Feedback("x", 0, "gate", 0, actions, (("a", True),))
        measured = Feedback("y", 0, "gate", 0, actions, (("a", False), ("b", True)))
        # A categorical assumption gives a tied margin, hence no change.
        categorical = table(
            rule,
            1,
            [
                Ballot("fit", 0, "fit", 0, actions, "b"),
                Ballot("x", 0, "gate", 0, actions, "a"),
                Ballot("y", 0, "gate", 0, actions, "b"),
            ],
        )
        self.assertEqual(categorical.solve().final, ((0,),))
        replay = BinaryReplay(rule, 1, [fit, hit, measured])
        self.assertEqual(replay.policies(), ((0,), (1,)))
        key, report = replay.budget()
        self.assertEqual((key, report.lower, report.upper), (("x", "b"), 1, 1))
        (a, left), (b, right) = replay.witnesses(*key)
        self.assertEqual((a, b), ((0,), (1,)))
        self.assertEqual((left, right), ({key: False}, {key: True}))
        self.assertEqual(replay.budget(cutoff=0)[1].upper, 0)
        with self.assertRaises(ValueError):
            BinaryReplay(rule, 1, [replace(fit, observed=(("a", True),))])
        with self.assertRaises(ValueError):
            BinaryReplay(rule, 1, [hit, hit])

    def test_reachability_matches_direct_binary_enumeration(self):
        rng = random.Random(663)
        choices = ("a", "b", "c")
        rule = Rule(((1, 0, 0),))
        for _ in range(60):
            inputs = []
            for epoch in range(3):
                fit = tuple((v, bool(rng.randrange(2))) for v in choices)
                inputs.append(Feedback(f"fit-{epoch}", epoch, "fit", 0, choices, fit))
                # Two programs may choose the same action and must share the reward.
                issued = tuple(rng.choice(choices) for _ in choices)
                inputs.append(
                    Feedback(
                        f"test-{epoch}",
                        epoch,
                        "gate",
                        0,
                        issued,
                        ((issued[0], bool(rng.randrange(2))),),
                    )
                )
            missing = [
                (v.uid, a) for v in inputs for a in set(v.choices) - dict(v.observed).keys()
            ]
            feasible = set()
            for bits in itertools.product((0, 1), repeat=len(missing)):
                world = dict(zip(missing, bits))
                weights = [1, 0, 0]
                selected = 0
                for row in inputs:
                    scores = [
                        dict(row.observed).get(a, world.get((row.uid, a))) for a in row.choices
                    ]
                    if row.split == "fit":
                        weights = [x + 4 * y for x, y in zip(weights, scores)]
                    else:
                        new = max(range(3), key=weights.__getitem__)
                        if weights[new] - weights[selected] > 1 and scores[new] > scores[selected]:
                            selected = new
                feasible.add((selected,))
            self.assertEqual(set(BinaryReplay(rule, 3, inputs).policies()), feasible)
