import json
import unittest
from dataclasses import replace

from routing import Decision, solve, validate_scene
from run_l7 import FIXTURE
from verify import verify


class WarehouseFixtureTests(unittest.TestCase):
    def setUp(self):
        self.scene = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_pencil_pair(self):
        validate_scene(self.scene)
        for closed, verdict, total in (
            ("upper_crossing", "YES", 15),
            ("lower_left_leg", "NO", 23),
        ):
            with self.subTest(closed=closed):
                decision = solve(self.scene, closed)
                self.assertEqual((decision.verdict, decision.total_min), (verdict, total))
                verify(self.scene, closed, decision)

    def test_exact_limit_and_strict_comparison_defect(self):
        self.scene["allowance_min"] = 15
        closed = "upper_crossing"
        decision = solve(self.scene, closed)
        self.assertEqual(decision.verdict, "YES")
        verify(self.scene, closed, decision)
        with self.assertRaisesRegex(ValueError, "Independent check failed"):
            verify(self.scene, closed, replace(decision, verdict="NO"))

    def test_fewer_edges_can_be_slower(self):
        # Closing a spur leaves two legal alternatives: 4+4 and 2+2+2.
        for aisle, minutes in zip(self.scene["aisles"], (2, 2, 2, 4, 4)):
            aisle["minutes"] = minutes
        self.scene["nodes"].append("spur")
        self.scene["aisles"].append({"id": "spur_lane", "ends": ["inspect", "spur"], "minutes": 1})
        self.scene["closures"][0] = "spur_lane"
        validate_scene(self.scene)
        decision = solve(self.scene, "spur_lane")
        self.assertEqual(decision.total_min, 15)
        verify(self.scene, "spur_lane", decision)
        slower = Decision("YES", 17, ("inspect", "lower_middle", "cold_room"))
        with self.assertRaisesRegex(ValueError, "Independent check failed"):
            verify(self.scene, "spur_lane", slower)

    def test_closed_aisle_in_witness_is_rejected_even_with_correct_numbers(self):
        decision = Decision("NO", 23, ("inspect", "lower_middle", "cold_room"))
        with self.assertRaisesRegex(ValueError, "Independent check failed"):
            verify(self.scene, "lower_left_leg", decision)

    def test_unreachable_goal(self):
        self.scene["aisles"] = [a for a in self.scene["aisles"] if a["id"] != "upper_right_leg"]
        validate_scene(self.scene)
        decision = solve(self.scene, "lower_left_leg")
        self.assertEqual(decision, Decision("UNREACHABLE", None, ()))
        verify(self.scene, "lower_left_leg", decision)

    def test_unknown_closure_is_rejected(self):
        self.scene["closures"][1] = "missing_lane"
        with self.assertRaisesRegex(ValueError, "Unknown aisle"):
            validate_scene(self.scene)


if __name__ == "__main__":
    unittest.main()
