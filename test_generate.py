import json
import tempfile
import unittest
from itertools import product
from pathlib import Path

from generate import CASES, TIERS, generate_pair, generate_scene
from routing import solve
from verify import verify


class GeneratorTests(unittest.TestCase):
    def test_seeded_cases_and_reference_paths(self):
        for seed, tier, case in product(range(20), TIERS, CASES):
            with self.subTest(seed=seed, tier=tier, case=case):
                scene = generate_scene(seed, tier, case)
                self.assertEqual(scene, generate_scene(seed, tier, case))
                self.assertEqual(len(scene["nodes"]), tier)
                totals, verdicts = set(), set()
                baseline = solve(scene, None)
                for closed in scene["closures"]:
                    decision = solve(scene, closed)
                    verify(scene, closed, decision)
                    totals.add(decision.total_min)
                    verdicts.add(decision.verdict)
                    if case == "harmless":
                        verify(scene, closed, baseline)
                self.assertEqual(len(totals), 1 if case == "harmless" else 2)
                self.assertEqual(len(verdicts), 2 if case == "flip" else 1)

    def test_raster_validation_and_blind_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            for tier, case in product(TIERS, CASES):
                root = Path(tmp) / f"{tier}-{case}"
                report = generate_pair(17, tier, case, root)
                self.assertEqual(len(report["maps"]), 2)
                for row in report["maps"]:
                    trial = root / Path(row["file"]).stem
                    self.assertEqual({p.name for p in (trial/"public").iterdir()}, {"map.png", "prompt.txt"})
                    ref = json.loads((trial/"reference.json").read_text())
                    self.assertEqual(ref["image_sha256"], row["sha256"])
            self.assertEqual(generate_pair(17, tier, case, root), report)
            with self.assertRaisesRegex(ValueError, "different contents"):
                generate_pair(18, tier, case, root)
