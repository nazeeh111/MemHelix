"""The mapping and the support statistic need no external benchmark content."""

import unittest
from types import SimpleNamespace

from research.teacher_replay import apply, coverage, related, validate_incoming


def memory(text, turns, images=()):
    return {
        "text": text,
        "metadata": {"source_dialogue_ids": list(turns), "source_image_ids": list(images)},
    }


class TeacherReplay(unittest.TestCase):
    def test_reordered_display_maps_into_original_bank(self):
        bank = [memory("West\nhall", ["a"]), memory("East", ["b"], ["photo"])]
        prefix = "Existing memories:\n[0]\ntext: East\nmetadata:\nlabel: B\n\n[1]\ntext: West\nhall\nmetadata:\n"
        view = related(prefix, bank)
        self.assertEqual([item["record_index"] for item in view], [1, 0])
        self.assertEqual(view[0]["text"], "East")
        self.assertNotIn("record_index", bank[0])
        self.assertEqual(related("Existing memories:\nNone\n", []), [])

    def test_no_positional_or_fuzzy_fallback(self):
        prefix = "Existing memories:\n[0]\ntext: West\nmetadata:\n"
        original = memory("West", ["a"])
        for bank in ([], [memory("West hall", ["a"])], [original, memory("West", ["b"])]):
            with self.assertRaisesRegex(ValueError, "ambiguous or absent"):
                related(prefix, bank)
        with self.assertRaisesRegex(ValueError, "nonsequential"):
            related(prefix.replace("[0]", "[2]"), [original])

    def test_fraction_of_cited_turns_and_images_is_averaged_per_question(self):
        rows = [memory("West", ["a"]), memory("East", ["a"], ["photo"])]
        self.assertEqual(coverage(rows, [{"a", "b"}, {"photo"}]), 0.75)
        self.assertEqual(coverage([], [{"a"}]), 0)
        self.assertEqual(coverage(rows[:1], [{"a", "b"}, {"photo"}]), 0.25)

    def test_malformed_last_block_cannot_be_skipped(self):
        text = "Existing memories:\n[0]\ntext: North\nmetadata:\n\n[1]\nbroken"
        with self.assertRaisesRegex(ValueError, "malformed display"):
            related(text, [memory("North", ["x"])])
        with self.assertRaisesRegex(ValueError, "missing display"):
            related("", [])

    def test_matching_speaker_and_session_do_not_replace_turn_verification(self):
        episode = {"segment_turns": [{"dialogue_id": "turn-a", "text": "orchid"}]}
        render = SimpleNamespace(format_observation_block=lambda turn, i: turn["text"])
        text = "Observation 0\n  dialogue_id: turn-a\ntext: orchid\n"
        validate_incoming(render, text, episode)
        with self.assertRaisesRegex(ValueError, "dialogue IDs"):
            validate_incoming(render, text.replace("turn-a", "turn-b"), episode)
        with self.assertRaisesRegex(ValueError, "observation disagrees"):
            validate_incoming(render, text.replace("orchid", "fern"), episode)

    def test_mutation_cannot_contaminate_an_omission(self):
        def mutate(rows, turns, batch, related_old_memories):
            rows[0]["metadata"]["source_dialogue_ids"].append("new")
            return rows.copy(), {}

        bank = [memory("West", ["old"])]
        with self.assertRaisesRegex(ValueError, "mutated"):
            apply(
                SimpleNamespace(apply_manager_action=mutate), bank, {"segment_turns": []}, [], []
            )
        self.assertEqual(bank, [memory("West", ["old"])])
