import random
import unittest
from dataclasses import replace

from memhelix.evolution.gates import Rule
from memhelix.evolution.index import STATES, A, Evidence, Question
from memhelix.evolution.repair import Ledger, Lesson


def small(prefer=4):
    return Rule(tuple(tuple(int(i == prefer) for i in range(A)) for _ in range(STATES)))


class Repair(unittest.TestCase):
    def test_never_cited_but_reverses_a_promotion(self):
        # The user saw only "red". The active latest rule kept showing it.
        # The never-served "blue" can change the learned controller.
        evidence = [
            Evidence("quiet", 1, "coral blue", "blue", "p", "user"),
            Evidence("public", 2, "orchid red", "red", "p", "offer"),
            Evidence("future", 10, "coral blue", "blue", "p", "user"),
        ]
        log = Ledger(evidence, small(), 1)
        for i, kind in enumerate(("fit", "gate")):
            log.add(Lesson(Question(kind, 3 + i, "coral blue", "p"), 0, kind, 6 + i, "blue"))
        original = log.table.rule.initial
        for row in log.observations.values():
            self.assertEqual(row.read(original), ("red", "public"))
        self.assertNotEqual(log.table.solve().final, (original,))
        work = log.retract(["quiet"])
        self.assertEqual(log.table.solve().final, (original,))
        self.assertEqual(work.changed_states, 2)
        self.assertEqual(log.observations["fit"].read(original), ("red", "public"))
        self.assertFalse(any("future" in seq for seq in log.observations["fit"].hits))
        self.assertTrue(log.validate())

    def test_transitive_descendants_delivered_label_and_new_top_k(self):
        evid = [Evidence(str(i), i, "document", str(i)) for i in range(8)]
        evid.extend(
            [
                Evidence("task", 9, "task", "q", parents=("2",)),
                Evidence("receipt", 10, "receipt", "ok", parents=("task",)),
            ]
        )
        log = Ledger(evid, small(), 2)
        log.add(Lesson(Question("old", 8, "document"), 0, "gate", 11, None, "4"))
        log.add(Lesson(Question("other", 9, "document"), 1, "fit", 12, "ok", parents=("receipt",)))
        log.add(Lesson(Question("drop", 10, "document"), 1, "gate", 13, None, "4"))
        log.revise_label("drop", "ok", parents=("receipt",), at=15)
        self.assertTrue(log.validate())
        with self.assertRaises(ValueError):
            log.revise_label("old", "4", at=16)
        work = log.retract(["7", "2"])
        self.assertEqual((work.removed, work.direct_lessons), (4, 2))
        self.assertEqual(log.observations["old"].hits[4], ("6", "5", "4"))
        self.assertIn(("old", 4), log.reverse["4"])
        self.assertTrue(log.validate())
        log.retract(["4", "6"])
        self.assertNotIn("4", log.reverse)
        self.assertEqual(log.observations["old"].hits[4], ("5", "3", "1"))
        self.assertTrue(log.validate())
        log.retract(lessons=["old"])
        self.assertFalse(log.observations)
        self.assertTrue(log.validate())

    def test_sequences_of_batches_with_rollback(self):
        rng = random.Random(3481)

        def words():
            return " ".join(
                rng.sample(["book", "today", "fly", "booked", "file", "train", "cancel"], 3)
            )

        for reader in ("first", "plurality"):
            evid = [
                Evidence(
                    f"s{i}",
                    i,
                    words(),
                    str(i % 4),
                    str(i % 3),
                    rng.choice(["user", "offer", "result"]),
                )
                for i in range(29)
            ]
            log = Ledger(evid, small(), 5, reader)
            for i in range(35):
                q = Question(str(i), i + 4, words(), str(i % 3))
                log.add(
                    Lesson(
                        q,
                        i // 7,
                        "fit" if i % 7 < 3 else "gate",
                        i + 5,
                        str(i % 4) if i % 7 < 5 else None,
                    )
                )
            copies = [log.copy() for _ in range(3)]
            for k in range(8):
                ids = [f"s{k}", f"s{28 - k}"]
                for trial, mode in zip(copies, ("lists", "query", "suffix")):
                    trial.retract(ids, mode=mode)
                    self.assertTrue(trial.validate())
                for cutoff in range(6):
                    self.assertEqual(len({x.table.solve(cutoff) for x in copies}), 1)
            self.assertEqual(len(log.index.sources), 29)
            self.assertTrue(log.validate())

    def test_preconditions(self):
        q = Question("a", 2, "red")
        log = Ledger([Evidence("x", 8, "hello", "v")], small(), 1)
        f = Lesson(q, 0, "fit", 3, "y")
        with self.assertRaises(ValueError):
            replace(f, delivered=2)
        with self.assertRaises(ValueError):
            log.add(replace(f, parents=("x",)))
        log.add(f)
        with self.assertRaises(KeyError):
            log.retract(["x", "missing"])
        self.assertTrue(log.validate())
