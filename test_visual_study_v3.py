import json
import shutil
import tempfile
import unittest
from pathlib import Path

from providers import PROVIDERS, RateLimited, json_text
import visual_study_v3 as v3


def manifest():
    return json.loads((v3.ROOT / "manifest.json").read_bytes())


def scene_for(item):
    return json.loads((v3.ROOT / item["pair"] / "scene.json").read_bytes())


def chat_reply(text, model="fake/model"):
    return {"model": model, "choices": [{"message": {"content": text}, "finish_reason": "stop"}]}


class StudyDesign(unittest.TestCase):
    def test_balance_margins_and_layout_variety(self):
        data = manifest()
        items = data["items"]
        yes = [i for i in items if i["verdict"] == "YES"]
        self.assertEqual((len(items), len(yes)), (200, 100))
        self.assertEqual(len({i["seed"] for i in items}), 100)
        self.assertEqual(len({scene_for(i)["lot"] for i in items[::2]}), 100)
        # Version 2 put 88 of 100 YES maps exactly on the limit; echoing it is now weak.
        self.assertLessEqual(data["baselines"]["limit_echo_exact"], 20)
        self.assertLessEqual(sum(i["margin"] == 0 for i in yes), 20)
        self.assertGreater(len({i["margin"] for i in items}), 20)
        self.assertGreaterEqual(data["baselines"]["distinct_layouts"], 15)
        eight = [scene_for(i) for i in items[::2] if i["tier"] == 8]
        self.assertFalse(any(all(a["minutes"] % 3 == 0 for a in s["aisles"]) for s in eight))
        self.assertTrue(any(a["minutes"] >= 10 for s in eight for a in s["aisles"]))

    def test_prompts_name_the_verdict_vocabulary(self):
        for mode in ("direct", "route", "graph", "scan"):
            self.assertIn("verdict (YES or NO)", v3.PROMPTS[mode])
        self.assertIn("INSUFFICIENT_EVIDENCE", v3.PROMPTS["missing-limit"])

    def test_schedule_covers_the_panel_and_every_map(self):
        data = manifest()
        jobs = [tuple(j) for j in data["schedule"]]
        self.assertEqual(len(jobs), len(set(jobs)))
        self.assertEqual({i for i, m in jobs if m == "direct"}, {i["id"] for i in data["items"]})
        panel = {i["id"] for i in data["items"] if int(i["pair"][1:]) <= v3.PANEL}
        for mode in v3.MODES:
            if mode != "direct":
                self.assertEqual({i for i, m in jobs if m == mode}, panel)
        self.assertTrue(all("scan_pixel_sha256" in i for i in data["items"] if i["id"] in panel))

    def test_freeze_is_reproducible(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(v3.make_set(Path(tmp) / "study"), manifest())


class Providers(unittest.TestCase):
    def test_chat_completion_payload_and_reply(self):
        sent = {}

        def post(url, payload, headers):
            sent.update(url=url, payload=payload, headers=headers)
            return chat_reply('{"verdict":"NO","total_min":9}', "qwen/qwen3.8-27b")

        groq = PROVIDERS["groq"]
        settings = groq.settings("qwen/qwen3.8-27b")
        raw = groq.send("qwen/qwen3.8-27b", settings, "question", b"png", "k", post=post)
        content = sent["payload"]["messages"][0]["content"]
        self.assertEqual(content[0]["text"], "question")
        self.assertTrue(content[1]["image_url"]["url"].startswith("data:image/png;base64,"))
        self.assertEqual(sent["headers"]["Authorization"], "Bearer k")
        self.assertEqual(groq.extract(raw)[:2], ('{"verdict":"NO","total_min":9}', "qwen/qwen3.8-27b"))
        self.assertNotIn("temperature", PROVIDERS["openai"].settings("m"))

    def test_gemini_skips_thought_parts(self):
        sent = {}

        def post(url, payload, headers):
            sent.update(url=url, payload=payload, headers=headers)
            return {"modelVersion": "gemini-x", "candidates": [{"finishReason": "STOP", "content": {
                "parts": [{"text": "thinking", "thought": True}, {"text": '{"verdict":"YES"}'}]}}]}

        gemini = PROVIDERS["gemini"]
        raw = gemini.send("gemini-x", gemini.settings("gemini-x"), "q", b"png", "k", post=post)
        self.assertIn("gemini-x:generateContent", sent["url"])
        self.assertEqual(sent["headers"], {"x-goog-api-key": "k"})
        self.assertEqual(gemini.extract(raw), ('{"verdict":"YES"}', "gemini-x", "STOP"))

    def test_anthropic_request_and_refusal(self):
        class Response:
            def to_dict(self):
                return {"model": "claude-opus-5-5", "stop_reason": "end_turn", "content": [
                    {"type": "thinking", "thinking": ""}, {"type": "text", "text": '{"verdict":"YES"}'}]}

        class Client:
            class messages:
                @staticmethod
                def create(**kwargs):
                    Client.kwargs = kwargs
                    return Response()

        try:
            import anthropic  # noqa: F401
        except ImportError:
            self.skipTest("The Anthropic SDK is needed only for live Claude runs.")
        claude = PROVIDERS["anthropic"]
        settings = claude.settings("claude-opus-5-5")
        self.assertNotIn("temperature", settings)
        raw = claude.send("claude-opus-5-5", settings, "q", b"png", "k", client=Client)
        blocks = Client.kwargs["messages"][0]["content"]
        self.assertEqual([b["type"] for b in blocks], ["image", "text"])
        self.assertEqual(claude.extract(raw)[0], '{"verdict":"YES"}')
        self.assertEqual(claude.extract({**raw, "stop_reason": "refusal"})[0], "")

    def test_one_code_fence_is_removed_for_every_provider(self):
        self.assertEqual(json_text('```json\n{"a": 1}\n```'), '{"a": 1}')
        self.assertEqual(json_text(' {"a": 1} '), '{"a": 1}')


class Runner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "study"
        data = manifest()
        data["schedule"] = data["schedule"][:12]
        needed = {job[0].split("/")[0] for job in data["schedule"]}
        for pair in needed:
            shutil.copytree(v3.ROOT / pair, self.root / pair)
        (self.root / "manifest.json").write_text(json.dumps(data))
        self.items = {i["id"]: i for i in data["items"]}

    def tearDown(self):
        self.tmp.cleanup()

    def test_throttle_pauses_then_resumes_and_replays(self):
        calls = []

        def send(model, settings, text, png, key):
            calls.append(text)
            if len(calls) == 5:
                raise RateLimited(None)
            return chat_reply('{"verdict":"YES","total_min":1}')

        with self.assertRaisesRegex(ValueError, "Collection paused"):
            self._run(send)
        partial = json.loads((self.root / "runs/groq--fake--model/report.json").read_bytes())
        self.assertEqual(sum(v["received"] for v in partial["metrics"].values()), 4)
        done = self._run(send)
        self.assertEqual(sum(v["received"] for v in done["metrics"].values()), 12)
        self.assertEqual(v3.run(self.root, "groq", "fake/model"), done)
        self.assertEqual(done["returned_models"], ["fake/model"])

    def test_tampered_reply_fails_replay(self):
        self._run(lambda *a: chat_reply('{"verdict":"NO","total_min":3}'))
        saved = next((self.root / "runs/groq--fake--model").glob("p*.json"))
        record = json.loads(saved.read_bytes())
        record["text"] = '{"verdict":"YES","total_min":3}'
        saved.write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, "differs"):
            v3.run(self.root, "groq", "fake/model")

    def _run(self, send):
        from unittest.mock import patch

        with patch("visual_study_v3.local_key", return_value="test"):
            return v3.run(self.root, "groq", "fake/model", live=True, send=send, sleep=lambda s: None)


class Scoring(unittest.TestCase):
    def test_route_credit_is_separate_from_verdict_wording(self):
        item = next(i for i in manifest()["items"] if i["verdict"] == "YES")
        scene = scene_for(item)
        closed = next(a["ends"] for a in scene["aisles"] if a["id"] == item["closed"])
        travel = item["total_min"] - scene["unload_min"] - scene["inspect_min"]
        reply = dict(route=item["route"], closed=closed, travel_min=travel,
                     total_min=item["total_min"], over_min=0, calculation="x")
        wording = v3.score(item, scene, "route", json.dumps({**reply, "verdict": "on time"}))
        self.assertEqual((wording["correct"], wording["route_and_time"]), (False, True))
        exact = v3.score(item, scene, "route", "```json\n" + json.dumps({**reply, "verdict": "YES"}) + "\n```")
        self.assertTrue(exact["correct"])
        echo = v3.score(item, scene, "scan", json.dumps({"verdict": "YES", "total_min": item["limit"]}))
        self.assertEqual(echo["correct"], item["margin"] == 0)


if __name__ == "__main__":
    unittest.main()
