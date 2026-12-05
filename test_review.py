import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw
from compare_routing import ROOT as PAIRS, compare, read_answer, request_for
from generate import generate_pair
from render import render_map
from run_l7 import FIXTURE
from validate import validate_readings
from visual_study import ROOT as STUDY, classify


class ReviewRegressions(unittest.TestCase):
    def test_same_pixels_different_compression_preserves_archived_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "pair"
            first = generate_pair(42, 6, "harmless", root)
            original = Image.Image.save

            def different(image, file, *args, **kwargs):
                return original(image, file, *args, compress_level=0, **kwargs)

            with patch.object(Image.Image, "save", different):
                alternate = generate_pair(42, 6, "harmless", Path(tmp) / "alternate")
                self.assertNotEqual(first["maps"][0]["sha256"], alternate["maps"][0]["sha256"])
                self.assertEqual(generate_pair(42, 6, "harmless", root), first)
            file = root / "map-a/public/map.png"
            with Image.open(file) as source:
                changed = source.copy()
            changed.putpixel((1, 1), (12, 13, 14))
            changed.save(file)
            with self.assertRaisesRegex(ValueError, "different contents"):
                generate_pair(42, 6, "harmless", root)

    def test_recompressed_reading_sheet_replays_same_model_response(self):
        trial = PAIRS / "p01/map-a"
        original = Image.Image.save

        def alternate(image, file, *args, **kwargs):
            return original(image, file, *args, compress_level=0, **kwargs)

        with patch.object(Image.Image, "save", alternate):
            req, geometry = request_for("assisted", (trial / "public/map.png").read_bytes())
        self.assertTrue(json.loads(read_answer(trial / "assisted.json", req, geometry))["verdict"])

    def test_erasing_a_printed_cost_fails_raster_verification(self):
        scene = json.loads(FIXTURE.read_bytes())
        closed = scene["closures"][0]
        image, labels = render_map(scene, closed)
        ImageDraw.Draw(image).rectangle(labels["lower_left_leg"], fill="#F4F6EF")
        with self.assertRaisesRegex(ValueError, "transcription"):
            validate_readings(scene, closed, image)

    def test_timeout_keeps_scheduled_denominators(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch("compare_routing.local_key", return_value="test"), patch(
                "compare_routing.collect", side_effect=TimeoutError("timeout")
            ):
                with self.assertRaisesRegex(ValueError, "Saved partial"):
                    compare(root, True)
            report = json.loads((root / "report.json").read_bytes())
            self.assertEqual(report["metrics"]["direct"]["scheduled_images"], 8)
            self.assertEqual(report["metrics"]["direct"]["received"], 0)

    def test_balanced_study_and_missing_evidence_contract(self):
        items = json.loads((STUDY / "manifest.json").read_bytes())["items"]
        self.assertEqual(
            (
                len(items),
                len({r["seed"] for r in items}),
                sum(r["verdict"] == "YES" for r in items),
            ),
            (200, 100, 100),
        )
        scene = json.loads((STUDY / items[0]["pair"] / "scene.json").read_bytes())
        self.assertEqual(
            classify(items[0], scene, "missing-limit", '{"verdict":"INSUFFICIENT_EVIDENCE"}')[0],
            True,
        )
