import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from evaluate import CONDITIONS, evaluate, freeze, summarize
from groq_trial import MODEL, run_prepared
from trial_l7 import PROMPT


class HeldOutTests(unittest.TestCase):
    def test_rejects_a_new_seed_on_a_development_layout(self):
        with tempfile.TemporaryDirectory() as tmp, patch("evaluate.DESIGN", ((815, 8, "flip", ()),)):
            with self.assertRaisesRegex(ValueError, "repeated topology"):
                freeze(Path(tmp))

    def test_freeze_balance_and_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frozen = freeze(root)
            self.assertEqual(len(frozen["items"]), 8)
            self.assertEqual(sum(item["verdict"] == "YES" for item in frozen["items"]), 4)
            self.assertEqual(len({tuple(job) for job in frozen["schedule"]}), 16)
            (root / "p01/map-a/public/prompt.txt").write_text("changed")
            with self.assertRaisesRegex(ValueError, "different contents"):
                freeze(root)

    def test_matched_requests_replay_without_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            calls = []
            def submit(trial, key, *, condition):
                def send(payload, _key):
                    self.assertEqual(len(payload["messages"]), 1)
                    content = payload["messages"][0]["content"]
                    self.assertEqual(content[0], {"type":"text", "text":PROMPT})
                    self.assertEqual([part["type"] for part in content[1:]],
                                     ["image_url"] if condition == "image" else [])
                    calls.append((trial, condition))
                    return json.dumps({"id": str(len(calls)), "model": MODEL, "choices": [
                        {"message":{"content":'{"verdict":"YES","total_min":1}'}}]}).encode()
                return run_prepared(trial, key, send, condition=condition)
            first = evaluate(root, live=True, submit=submit, get_key=lambda:"test")
            self.assertEqual(len(set(calls)), 16)
            self.assertEqual(evaluate(root, get_key=Mock(side_effect=AssertionError)), first)
            for condition in CONDITIONS:
                metrics = first["metrics"][condition]
                self.assertEqual(metrics["received"], 8)
                self.assertEqual(metrics["exact_pairs"], 0)
                self.assertEqual(metrics["false_yes"], 4)

    def test_unreturned_items_stay_in_denominator(self):
        items = [{"id":"a","pair":"1","verdict":"NO"}, {"id":"b","pair":"1","verdict":"YES"}]
        metrics = summarize(items, {"a":None, "b":None})
        self.assertEqual((metrics["received"], metrics["scheduled_images"], metrics["scheduled_pairs"]),
                         (0, 2, 1))
