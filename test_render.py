import json
import tempfile
import unittest
from pathlib import Path

from PIL import ImageDraw

from render import FLOOR, render_map
from render_l7 import export_pair
from run_l7 import FIXTURE
from validate import marker_window, validate_geometry, validate_pixels, validate_twins


class FloorPlanTests(unittest.TestCase):
    def setUp(self):
        self.scene = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.a, self.b = self.scene["closures"]
        self.first, self.labels = render_map(self.scene, self.a)
        self.second, _ = render_map(self.scene, self.b)

    def test_erased_x(self):
        ImageDraw.Draw(self.first).rectangle(marker_window(self.scene, self.a), fill=FLOOR)
        with self.assertRaisesRegex(ValueError, "Missing closure"):
            validate_pixels(self.scene, self.a, self.first)

    def test_x_on_wrong_aisle(self):
        with self.assertRaisesRegex(ValueError, "centroid misses"):
            validate_pixels(self.scene, self.a, self.second)

    def test_extra_x(self):
        x1, y1, x2, y2 = marker_window(self.scene, self.b)
        box = (x1, y1, x2+1, y2+1)
        self.first.paste(self.second.crop(box), box)
        with self.assertRaisesRegex(ValueError, "Multiple"):
            validate_pixels(self.scene, self.a, self.first)

    def test_marker_with_a_missing_diagonal(self):
        x1, y1, _, _ = marker_window(self.scene, self.a)
        ImageDraw.Draw(self.first).rectangle((x1+4, y1+4, x1+10, y1+10), fill=FLOOR)
        with self.assertRaisesRegex(ValueError, "diagonal"):
            validate_pixels(self.scene, self.a, self.first)

    def test_cost_label_shifted_onto_lane(self):
        x1, y1, x2, y2 = self.labels[self.a]
        self.labels[self.a] = (x1, y1+26, x2, y2+26)
        with self.assertRaisesRegex(ValueError, "Label collision"):
            validate_geometry(self.scene, self.a, self.labels)

    def test_unrelated_pixel_change(self):
        self.second.putpixel((31,31), (1,2,3))
        with self.assertRaisesRegex(ValueError, "outside the closure windows"):
            validate_twins(self.scene, self.first, self.second)

    def test_two_clean_exports_match_and_have_verified_decisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = export_pair(self.scene, Path(tmp)/"one")
            second = export_pair(self.scene, Path(tmp)/"two")
            self.assertEqual(first, second)
            for row in first["maps"]:
                filename = row["file"]
                self.assertEqual((Path(tmp)/"one"/filename).read_bytes(),
                                 (Path(tmp)/"two"/filename).read_bytes())
                self.assertLessEqual(row["centroid_error_px"], 2)
            self.assertEqual([(r["verdict"], r["total_min"]) for r in first["maps"]],
                             [("YES",15), ("NO",23)])
