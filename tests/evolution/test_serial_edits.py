"""Interleave genuine SQLite edits with stale readers and a separate lineage oracle."""

import random
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from memhelix.canonical import inspect_questions
from memhelix.evolution import Manager
from memhelix.workbench import trace


class SerialEdits(unittest.TestCase):
    def test_sequential_edits_preserve_only_live_lineage(self):
        for reader in ("first", "plurality"):
            with self.subTest(reader=reader), tempfile.TemporaryDirectory() as tmp:
                self.exercise(Path(tmp) / "history.sqlite", reader)

    def exercise(self, path, reader):
        rng = random.Random(777)
        sources = {}
        grades = {}
        removed = set()
        scopes = ("art", "supply", "delivery")

        def closure(uid):
            # Compute the least fixed point by repeatedly scanning parents.
            # No reverse links, SQL tables or retirement responses are used.
            dead = {uid}
            while True:
                old = len(dead)
                dead.update(
                    k for k, (_, parents, _) in sources.items() if dead.intersection(parents)
                )
                dead.update(k for k, parents in grades.items() if dead.intersection(parents))
                if len(dead) == old:
                    break
            for k in dead:
                sources.pop(k, None)
                grades.pop(k, None)
            removed.update(dead)

        def compare(m):
            state = m.inspect()
            self.assertEqual(set(state["inputs"]), set(sources))
            self.assertEqual(set(state["lessons"]), set(grades))
            self.assertEqual(state["retired"], len(removed))
            self.assertEqual(set(m._serve.index.data), set(sources))
            self.assertEqual(set(m._log.index.data), set(sources))
            self.assertFalse(removed.intersection(m._log.reverse))
            self.assertFalse(removed.intersection(m._log.dependencies))
            for uid in sources:
                for question, _ in m._log.reverse.get(uid, ()):
                    self.assertIn(question, grades)
            for scope in scopes:
                packet = inspect_questions(m, "status", scope=scope)
                self.assertTrue(set(packet["fixed"]) <= grades.keys())
                for opt in packet["alternatives"]:
                    self.assertEqual(bool(opt["value"]), bool(opt["sources"]))
                    for src in opt["sources"]:
                        self.assertEqual(sources[src][0], scope)
                    groups = trace(m, "status", scope=scope)["programs"]
                    eligible = [x for x in groups if x["value"] == opt["value"]]
                    self.assertTrue(eligible)
                    consulted = set()
                    for record in eligible:
                        ids = record["ranked"]
                        votes = ids if reader == "plurality" else ids[:1]
                        self.assertEqual(record["unread"], ids[len(votes) :])
                        choices = [sources[x][2].decode().split()[-1] for x in votes]
                        counts = Counter(choices)
                        self.assertEqual(
                            opt["value"], max(choices, key=counts.get) if votes else ""
                        )
                        agreeing = [
                            k for k, v in zip(votes, choices, strict=True) if v == opt["value"]
                        ]
                        self.assertEqual(record["matching"], agreeing)
                        self.assertEqual(
                            record["other_votes"], [k for k in votes if k not in agreeing]
                        )
                        consulted.update(votes)
                    self.assertEqual(set(opt["sources"]), consulted)
            self.assertTrue(m.validate())

        def add(writer, ordinal, parents=(), replace=None):
            scope = scopes[ordinal % len(scopes)]
            value = "value-" + str(ordinal)
            body = f"status update {ordinal} {value}".encode()
            if replace is None:
                key = writer.add("document", body, scope=scope, value=value, parents=parents)
            else:
                key = writer.correct(
                    replace, "document", body, scope=scope, value=value, parents=parents
                )
                closure(replace)
            self.assertNotIn(key, removed)
            sources[key] = (scope, tuple(parents), body)
            return key

        with Manager(path, reader=reader) as first, Manager(path) as second:
            roots = [add(first, i) for i in range(6)]
            for t in range(6):
                a, b = rng.sample(list(sources), 2)
                mixed = add(first, 10 + 2 * t, [a, b])
                child = add(first, 11 + 2 * t, [mixed])
                for kind, key in (("fit", mixed), ("gate", child)):
                    scope, _, body = sources[key]
                    uid = first.issue("status", scope=scope, split=kind)["uid"]
                    first.deliver(uid, label=body.decode().split()[-1], parents=[key])
                    grades[uid] = (key,)
                first.seal()
            # Make one long chain and give the last node a second parent.
            parent = roots[0]
            for j in range(8):
                parent = add(first, 30 + j, [parent] if j < 7 else [parent, roots[1]])
            compare(second)
            for i in range(12):
                writer, observer = (first, second) if i % 2 == 0 else (second, first)
                stale = roots[0] if i == 0 else rng.choice(list(sources))
                if i % 2 == 0:
                    add(writer, 50 + i, replace=stale)
                else:
                    writer.withdraw(stale)
                    closure(stale)
                writer.rebuild()
                writer.rollback(rng.randrange(7))
                compare(observer)
                with self.assertRaises(KeyError):
                    observer.original(stale)
                if i % 3 == 0:
                    add(observer, 80 + i, rng.sample(list(sources), min(2, len(sources))))
                observer.rollback(6)
                compare(writer)
        with Manager(path) as reopened:
            compare(reopened)
            for uid, (_, _, body) in sources.items():
                self.assertEqual(reopened.original(uid), body)
            for uid in removed:
                with self.assertRaises(KeyError):
                    reopened.inspect(uid)
