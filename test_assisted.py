import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

from assisted import prepare_reading, read_geometry, route_transcription
from compare_routing import ROOT, compare, read_answer, request_for
from generate import TIERS, generate_scene
from render import render_map
from run_l7 import FIXTURE


class AssistedRouteTests(unittest.TestCase):
    def test_pixel_geometry_matches_every_open_aisle_across_tiers(self):
        for tier in TIERS:
            for seed, case in enumerate(("flip", "same-verdict", "harmless")):
                scene = generate_scene(seed, tier, case)
                positions = scene["floor_plan"]["nodes"]
                for closure in scene["closures"]:
                    with self.subTest(tier=tier, seed=seed, closure=closure):
                        image, _ = render_map(scene, closure)
                        edges, _, bays = read_geometry(image)
                        expected = {
                            frozenset(tuple(positions[node]) for node in edge["ends"])
                            for edge in scene["aisles"] if edge["id"] != closure
                        }
                        self.assertEqual({frozenset(edge) for edge in edges}, expected)
                        self.assertEqual(set(bays), {tuple(positions[scene[k]]) for k in ("start","goal")})

    def test_two_public_pngs_and_inclusive_deadline(self):
        # Same handwritten readings, except the closed aisle is omitted in each twin.
        root = FIXTURE.parents[1] / "outputs/l7"
        for name, values, total in (("map-a", [4, 4, 3, 3], 15), ("map-b", [6, 4, 4, 3], 23)):
            edges, bays, _ = prepare_reading((root / (name + ".png")).read_bytes())
            text = json.dumps(dict(minutes=values, unload=5, inspect=4, limit=total))
            self.assertEqual(
                route_transcription(edges, bays, text), {"verdict": "YES", "total_min": total}
            )

    def test_cannot_route_erased_marker_or_partial_transcription(self):
        root = FIXTURE.parents[1] / "outputs/l7/map-a.png"
        with Image.open(root) as source:
            edited = source.convert("RGB")
        ImageDraw.Draw(edited).rectangle((416, 164, 448, 196), fill="white")
        with self.assertRaises(ValueError):
            read_geometry(edited)
        edges, bays, _ = prepare_reading(root.read_bytes())
        for values in ([3], [True] * len(edges), [-1] * len(edges)):
            with self.assertRaises(ValueError):
                route_transcription(
                    edges, bays, json.dumps(dict(minutes=values, unload=5, inspect=4, limit=20))
                )

    def test_first_saved_reply_is_bound_to_its_input(self):
        trial = ROOT / "p01/map-a"
        request, geometry = request_for("assisted", (trial / "public/map.png").read_bytes())
        request["temperature"] = 1
        with self.assertRaisesRegex(ValueError, "Request differs"):
            read_answer(trial / "assisted.json", request, geometry)

    def test_uncollected_comparison_keeps_all_denominators(self):
        with TemporaryDirectory() as directory:
            report = compare(Path(directory))
            for arm in ("direct", "assisted"):
                self.assertEqual(report["metrics"][arm]["received"], 0)
                self.assertEqual(report["metrics"][arm]["scheduled_images"], 8)
