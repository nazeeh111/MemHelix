"""Compare durable state with a small independent reference graph."""

import random
import tempfile
import unittest
from pathlib import Path

from memhelix import Manager, Memory, Recipe
from memhelix.policy import MODEL_DIR


class WithdrawalHistory(unittest.TestCase):
    def test_repeated_changes_do_not_reintroduce_withdrawals(self):
        policies = [
            Manager.load(),
            Manager.load(MODEL_DIR / "starter.json"),
            Manager.random(37).clone(Recipe(True, True, True, True)),
        ]
        for seed in (7, 31, 97):
            rng = random.Random(seed)
            live, parents, retired = {}, {}, {}
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "state.sqlite"
                for i in range(48):
                    # Reopening forces every transition through the persisted source ledger.
                    with Memory(path) as db:
                        word = f"tideglass{seed}pulse{i:03d}"
                        if i % 6 == 5:
                            if i % 12 == 11:
                                db.rollback(rng.randint(1, len(db.revisions())))
                            else:
                                db.migrate(
                                    rng.choice(policies), mode=rng.choice(["selective", "rebuild"])
                                )
                        elif i % 5 in (3, 4) and live:
                            root = rng.choice(list(live))
                            affected = {root}
                            for uid in live:
                                if any(p in affected for p in parents[uid]):
                                    affected.add(uid)
                            if i % 5 == 3:
                                successor = db.correct(root, word)
                                live[successor] = word
                                parents[successor] = parents[root]
                            else:
                                self.assertEqual(set(db.delete(root)), affected)
                            for uid in affected:
                                retired[uid] = live.pop(uid)
                        else:
                            deps = rng.sample(list(live), rng.randint(0, min(2, len(live))))
                            uid = db.put("chat", word, parents=deps)
                            live[uid], parents[uid] = word, deps
                        self.assertEqual({s["id"] for s in db.list()}, set(live))
                        self.assertEqual(db.audit()["retired"], len(retired))
                        self.assertEqual(len(db.list()), len(live))
                with Memory(path) as db:
                    for idx, m in enumerate(policies):
                        db.migrate(m, mode="rebuild")
                        db.rollback(idx + 1)
                        self.assertTrue(db.audit()["valid"])
                        for uid, word in retired.items():
                            with self.assertRaises(KeyError):
                                db.inspect(uid, raw=True)
                            self.assertEqual(db.ask(word)["evidence"], [])
                        for uid, word in live.items():
                            self.assertEqual(db.inspect(uid)["text"], word)
                            self.assertEqual(db.ask(word)["evidence"], [uid])
                # Limited physical check on this closed test database, no claim about backups.
                raw = path.read_bytes()
                self.assertTrue(retired)
                for word in retired.values():
                    self.assertNotIn(word.encode(), raw)
