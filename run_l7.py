"""Run both warehouse twins from the shared pencil fixture."""

import json
from pathlib import Path

from routing import solve, validate_scene
from verify import verify


FIXTURE = Path(__file__).resolve().parent / "fixtures" / "l7.json"


def main():
    scene = json.loads(FIXTURE.read_text(encoding="utf-8"))
    validate_scene(scene)
    rows = []
    for closed in scene["closures"]:
        decision = solve(scene, closed)
        verify(scene, closed, decision)
        rows.append((closed, decision))

    print(f"Lot {scene['lot']} | Allowance {scene['allowance_min']} min")
    for closed, decision in rows:
        timing = "no legal route" if decision.total_min is None else f"{decision.total_min} min"
        print(f"Closed {closed}: {decision.verdict}, {timing} | independently verified")
        if decision.route:
            print("  " + " -> ".join(decision.route))


if __name__ == "__main__":
    main()
