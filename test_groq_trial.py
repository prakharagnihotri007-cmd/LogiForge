import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from urllib.error import HTTPError

from groq_trial import MODEL, run
from groq_pair import complete_pair
from trial_l7 import PROMPT


class GroqTrialTests(unittest.TestCase):
    def test_same_verdict_control_reuses_received_map_after_interruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            original = Path(tmp) / "original"
            sent = []
            def submit(target, key, *, image_name, allowance_min):
                sent.append(image_name)
                if len(sent) == 2:
                    raise TimeoutError("simulated interruption")
                minutes = {"map-a.png": 15, "map-b.png": 23}[image_name]
                text = json.dumps({"verdict": "YES", "total_min": minutes})
                raw = json.dumps({"id": image_name, "model": MODEL,
                                  "choices": [{"message": {"content": text}}]}).encode()
                return run(target, key, Mock(return_value=raw), image_name=image_name,
                           allowance_min=allowance_min)

            opts = {"same_verdict": True, "submit": submit, "get_key": lambda: "test"}
            with self.assertRaises(TimeoutError):
                complete_pair(original, **opts)
            partial = complete_pair(original, same_verdict=True, offline=True)
            self.assertIsNotNone(partial["map_a"])
            self.assertIsNone(partial["map_b"])
            report = complete_pair(original, **opts)
            self.assertEqual(sent, ["map-a.png", "map-b.png", "map-b.png"])
            self.assertEqual(report["map_a"]["reference"], {"verdict": "YES", "total_min": 15})
            self.assertEqual(report["map_b"]["reference"], {"verdict": "YES", "total_min": 23})
            self.assertEqual(report["exact_pairs"], {"correct": 1, "total": 1})
            self.assertEqual(report["false_assurances"], {"count": 0, "true_no": 0})
            self.assertFalse(original.exists())
            self.assertEqual(complete_pair(original, same_verdict=True, offline=True), report)

    def test_pair_adds_only_the_new_map_then_replays_without_key(self):
        def fake_reply(minutes, verdict):
            return json.dumps({"id": f"test-{minutes}", "model": MODEL, "choices": [
                {"message": {"content": json.dumps({"verdict": verdict, "total_min": minutes})}}
            ]}).encode()

        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp) / "original"
            run(trial, "test", Mock(return_value=fake_reply(22, "NO")))
            self.assertEqual(complete_pair(trial, offline=True)["status"], "awaiting 15-minute twin")
            send = Mock(return_value=fake_reply(15, "YES"))
            def submit(target, key, *, image_name):
                return run(target, key, send, image_name=image_name)
            report = complete_pair(trial, submit=submit, get_key=lambda: "test")
            send.assert_called_once()
            self.assertEqual(report["verdicts"], {"correct": 2, "total": 2})
            self.assertEqual(report["exact_images"], {"correct": 1, "total": 2})
            self.assertEqual(report["exact_pairs"], {"correct": 0, "total": 1})
            self.assertEqual(complete_pair(trial, get_key=Mock(side_effect=AssertionError)), report)

    def test_only_public_inputs_sent_and_response_saved_before_scoring(self):
        text = '{"verdict":"NO","total_min":22}'
        raw = json.dumps({"id": "test-id", "model": MODEL, "choices": [
            {"message": {"content": text}, "finish_reason": "stop"}]}).encode()
        send = Mock(return_value=raw)
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp) / "trial"
            folder, result = run(trial, "test-only-secret", send)
            send.assert_called_once()
            payload, key = send.call_args.args
            self.assertEqual(key, "test-only-secret")
            message, = payload["messages"]
            prompt, image = message["content"]
            self.assertEqual(prompt["text"], PROMPT)
            url = image["image_url"]["url"]
            self.assertEqual(base64.b64decode(url.removeprefix("data:image/png;base64,")),
                             (trial/"public"/"map.png").read_bytes())
            self.assertEqual((folder/"response.json").read_bytes(), raw)
            self.assertEqual((folder/"assistant.txt").read_text(), text)
            self.assertNotIn(key, (folder/"result.json").read_text())
            self.assertTrue(result["score"]["verdict_correct"])
            self.assertFalse(result["score"]["exact_correct"])

    def test_rate_limit_records_one_failed_attempt(self):
        send = Mock(side_effect=HTTPError("https://example.invalid", 429, "", {"Retry-After": "7"}, None))
        with tempfile.TemporaryDirectory() as tmp:
            folder, result = run(Path(tmp)/"trial", "test-only", send)
            send.assert_called_once()
            self.assertEqual(result["retry_after"], "7")
            self.assertEqual(result["status"], "http_error")
            self.assertFalse((folder/"assistant.txt").exists())
