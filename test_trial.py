import json
import tempfile
import unittest
from pathlib import Path

from trial_l7 import prepare, replay, score


class TrialTests(unittest.TestCase):
    def test_scorer_contract(self):
        ref = {"verdict": "NO", "total_min": 23}
        examples = [
            ('{"verdict":"NO","total_min":23}', "valid", True, True, False),
            ('{"verdict":"NO","total_min":22}', "valid", True, False, False),
            ('{"verdict":"YES","total_min":15}', "valid", False, False, True),
            ('{"verdict":"NO","total_min":true}', "invalid", False, False, False),
            ('{"verdict":"NO","total_min":null}', "invalid", False, False, False),
            ('{"verdict":"NO","total_min":22,"total_min":23}', "invalid", False, False, False),
            ("NO, 23 minutes", "invalid", False, False, False),
            ("", "missing", False, False, False),
        ]
        for text, status, verdict, exact, false_yes in examples:
            with self.subTest(text=text):
                result = score(text, ref)
                self.assertEqual(
                    (result["reply_status"], result["verdict_correct"], result["exact_correct"],
                     result["false_assurance"]), (status, verdict, exact, false_yes)
                )
        unreachable = {"verdict": "UNREACHABLE", "total_min": None}
        self.assertTrue(score(json.dumps(unreachable), unreachable)["exact_correct"])

    def test_prepare_and_replay_one_blind_item(self):
        with tempfile.TemporaryDirectory() as directory:
            trial = Path(directory) / "trial"
            prepare(trial)
            self.assertEqual({p.name for p in (trial/"public").iterdir()}, {"map.png", "prompt.txt"})
            reply = trial / "sample.txt"
            reply.write_text('{"verdict":"NO","total_min":23}', encoding="utf-8")
            prepare(trial)
            self.assertTrue(replay(trial, reply)["exact_correct"])
            (trial/"public"/"prompt.txt").write_text("Changed", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Prepared input changed"):
                replay(trial, reply)
            with self.assertRaisesRegex(ValueError, "Existing trial differs"):
                prepare(trial)
