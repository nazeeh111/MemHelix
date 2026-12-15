import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from memhelix.fixtures import swatch
from memhelix.policy import PLANS, Manager, Recipe, Source, projection
from memhelix.reader import get_reader, rank
from memhelix.store import Memory
from research.contract import accept
from research.learn import Rewards
from research.metrics import build, evaluate_probe
from research.population import History, Probe, Session, episodes, gallery, generated


class Alignment(unittest.TestCase):
    def test_same_time_and_read_clock(self):
        m = Manager.random()
        for value in m.weights.values():
            value.fill(0)
        m.weights["w"][5, 0] = 64
        m.weights["write"][0, 2] = 2
        m.weights["write_b"][0] = 1
        m.recipe = Recipe(recency=True)
        s = Session(
            (Source("1", "chat", "orchid amber", 1), Source("2", "chat", "orchid azure blue", 1)),
            (),
        )
        h = History("u", (s, Session((Source("3", "chat", "orchid saffron blue", 2),), ())), ())
        with Memory(":memory:", manager=m) as store:
            ids = []
            for session in h.sessions:
                ids.extend(
                    store.put_session(
                        [{"kind": t.kind, "body": t.text} for t in session.sources],
                        at=session.sources[0].at,
                    )
                )
            store.advance()
            for mode in ("initial", "selective", "rebuild", "rollback"):
                if mode == "rollback":
                    store.rollback(1)
                elif mode != "initial":
                    store.migrate(m, mode=mode)
                self.assertTrue(store.audit()["valid"])
                expected = build(m, h)
                self.assertEqual([c.plan for c in expected], ["pointer", "pointer", "full"])
                for uid, card in zip(ids, expected):
                    self.assertEqual(store.inspect(uid)["plan"], card.plan)
                    self.assertEqual(store.inspect(uid)["keys"], sorted(card.keys))
                q = "orchid"
                hits = rank(q, expected, m.recipe, 3)
                answer = get_reader().answer(q, hits, 3)
                actual = store.ask(q)
                self.assertEqual(actual["clock"], 3)
                self.assertEqual(actual["answer"], answer["answer"])
                self.assertEqual(
                    actual["evidence"], [ids[int(uid) - 1] for uid in answer["evidence"]]
                )
                self.assertEqual([hit["score"] for hit in actual["hits"]], [v for _, v in hits])
                self.assertEqual(
                    actual["source"], ids[int(answer["source"]) - 1] if answer["source"] else None
                )

    def test_table_equals_private_banks(self):
        h = generated("alignment", 0)
        rng = np.random.default_rng(394)
        for recipe in (Recipe(), Recipe(True, True, True, True)):
            m = Manager.random().clone(recipe)
            prefix = []
            for session in h.sessions:
                now = session.sources[0].at
                table = Rewards(prefix, session, recipe, False)
                a = rng.integers(0, 4, (8, len(session.sources)))
                for row, fast in zip(a, table.run(a)):
                    add = [projection(s, PLANS[i], recipe) for s, i in zip(session.sources, row)]
                    results = []
                    for q in session.probes:
                        hits = rank(q.question, prefix + add, recipe, now)
                        answer = get_reader().answer(q.question, hits, now, action=q.action)
                        score = evaluate_probe(q, answer)
                        results.append(score["correct"] + 0.12 * score["hit"])
                    charge = 0.012 * np.mean([min(1, len(c.keys) / 30) for c in add])
                    self.assertAlmostEqual(fast, np.mean(results) - charge)
                prefix += m.write(session.sources, prefix)

    def test_image_clue_and_unavailable_clue(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = episodes(tmp)
            path.parent.mkdir(parents=True)
            row = {
                "sample_id": "Lin",
                "episode_index": 0,
                "data_name": "fixture",
                "end_turn": 1,
                "segment_turns": [
                    {
                        "text": "A photo",
                        "images": [{"img_id": "I1", "caption": "iris"}],
                        "dialogue_id": "D1:1",
                    }
                ],
                "qa_group": [
                    {
                        "completion_turn": 0,
                        "clue": ["I1"],
                        "question": "Which photo?",
                        "gold_answer": "I1",
                        "category": "VS",
                    }
                ],
            }
            path.write_text(json.dumps(row))
            q = gallery(tmp, "dev")[0].later[0]
            self.assertEqual(q.support, ("D1:1",))
            self.assertEqual(
                evaluate_probe(q, {"source": "D1:1", "evidence": ["D1:1"], "answer": "I1"})[
                    "correct"
                ],
                1,
            )
            row["qa_group"][0]["clue"] = ["D2:2"]
            path.write_text(json.dumps(row))
            with self.assertRaisesRegex(ValueError, "future"):
                gallery(tmp, "dev")

    def test_same_image_corrected_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "store.sqlite"
            body = swatch("blue")
            with Memory(path, manager=Manager.random()) as s:
                old = s.put("image", body, title="Wrongword", media="image/png")
                child = s.put("chat", "discard this", parents=[old])
                new = s.correct(old, body, title="Rightword")
                for mode in ("selective", "rebuild"):
                    s.migrate(Manager.random(23), mode=mode)
                    self.assertTrue(s.audit()["valid"])
                    self.assertEqual(s.inspect(new)["title"], "Rightword")
                s.rollback(1)
            with Memory(path) as s:
                self.assertTrue(s.verify(new, body))
                self.assertEqual(s.ask("Wrongword")["evidence"], [])
                self.assertEqual(s.inspect(new)["locator"]["label_from_client"], "Rightword")
                for uid in (old, child):
                    with self.assertRaises(KeyError):
                        s.inspect(uid)
                with self.assertRaises(ValueError):
                    s.put("image", body, title="Wrongword", media="image/png")
                s.delete(new)
                with self.assertRaises(ValueError):
                    s.put("image", body, title="Rightword", media="image/png")

    def test_equal_probe_weight_within_history(self):
        old = {"utility": 20 / 46}
        new = {"utility": (20 + 3 - 2) / 46}
        self.assertTrue(accept("service", old, new, True))
        self.assertFalse(accept("service", old, new, False))
        self.assertFalse(accept("service", old, old, True))
