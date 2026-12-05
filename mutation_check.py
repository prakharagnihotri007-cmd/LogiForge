"""Break the v3 pipeline on purpose and confirm that its checks notice every time.

Each mutant changes one thing the benchmark depends on: the closure mark, a printed
number, the twin difference, the reference solver or the scorer. A mutant is killed
when the independent check raises (or the scorer rejects the reply). Mutants that
cannot change the answer on a given map are reported as equivalent, not as kills.
"""

import argparse
import json
import time
from dataclasses import replace
from pathlib import Path

from PIL import Image, ImageDraw

from render import FLOOR
from routing import solve
from validate import marker_window, validate_pixels, validate_readings, validate_twins
from verify import verify
import visual_study_v3 as v3

OUT = Path("outputs/validation/mutation-report.json")


def load(root):
    manifest = json.loads((root / "manifest.json").read_bytes())
    for item in manifest["items"]:
        folder = root / item["pair"]
        scene = json.loads((folder / "scene.json").read_bytes())
        letter = item["id"][-1]
        twin = "b" if letter == "a" else "a"
        yield (item, scene, Image.open(folder / f"{letter}.png").convert("RGB"),
               Image.open(folder / f"{twin}.png").convert("RGB"))


def raises(check):
    try:
        check()
    except ValueError:
        return True
    return False


def changed(scene, **fields):
    copy = json.loads(json.dumps(scene))
    copy.update(fields)
    return copy


def image_mutants(item, scene, image, twin):
    closed = item["closed"]
    other = next(c for c in scene["closures"] if c != closed)

    def erase_mark():
        broken = image.copy()
        ImageDraw.Draw(broken).rectangle(marker_window(scene, closed), fill=FLOOR)
        validate_pixels(scene, closed, broken)

    def number(index):
        aisles = json.loads(json.dumps(scene["aisles"]))
        aisles[index]["minutes"] += 1
        drawn, _ = v3.draw_map(changed(scene, aisles=aisles), closed)
        validate_readings(scene, closed, drawn)

    def label(field):
        drawn, _ = v3.draw_map(changed(scene, **{field: scene[field] + 1}), closed)
        validate_readings(scene, closed, drawn)

    def stray_ink():
        broken = twin.copy()
        ImageDraw.Draw(broken).rectangle((4, 4, 7, 7), fill="#000000")
        validate_twins(scene, image, broken)

    pick = int(item["pair"][1:]) % len(scene["aisles"])
    return {
        "closure mark erased": erase_mark,
        "closure mark on the twin's aisle": lambda: validate_pixels(scene, closed, twin),
        "one printed aisle time changed": lambda: number(pick),
        "printed limit changed": lambda: label("allowance_min"),
        "printed unloading time changed": lambda: label("unload_min"),
        "stray ink outside the closure windows": stray_ink,
    }


def uses(scene, route, aisle_id):
    ends = next(set(a["ends"]) for a in scene["aisles"] if a["id"] == aisle_id)
    return any({u, v} == ends for u, v in zip(route, route[1:]))


def solver_mutants(scene, closed):
    right = solve(scene, closed)
    handling = scene["unload_min"] + scene["inspect_min"]
    ignored = solve(scene, None)
    strict = replace(right, verdict="YES" if right.total_min < scene["allowance_min"] else "NO")
    return {
        "solver ignores the closure": ignored,
        "deadline uses < instead of <=": strict,
        "total is off by one minute": replace(right, total_min=right.total_min + 1),
        "handling time left out": replace(right, total_min=right.total_min - handling),
    }, right


def scorer_mutants(item):
    flipped = "NO" if item["verdict"] == "YES" else "YES"
    return {
        "reply with the verdict flipped": dict(verdict=flipped, total_min=item["total_min"]),
        "reply with the total off by one": dict(verdict=item["verdict"], total_min=item["total_min"] + 1),
        "reply in other verdict words": dict(verdict="on time" if item["verdict"] == "YES" else "late",
                                             total_min=item["total_min"]),
    }


def main(root=v3.ROOT, out=OUT):
    started = time.perf_counter()
    tally = {}

    def record(group, name, killed, applicable=True):
        row = tally.setdefault(name, dict(group=group, applicable=0, killed=0, equivalent=0))
        if not applicable:
            row["equivalent"] += 1
            return
        row["applicable"] += 1
        row["killed"] += bool(killed)

    accepted = 0
    for item, scene, image, twin in load(root):
        for name, check in image_mutants(item, scene, image, twin).items():
            if name == "stray ink outside the closure windows" and item["id"].endswith("b"):
                continue  # one twin check per pair
            record("image", name, raises(check))
        mutants, right = solver_mutants(scene, item["closed"])
        for name, decision in mutants.items():
            # A mutant matters on this map only if it changes the answer or walks the closed aisle.
            matters = ((decision.verdict, decision.total_min) != (right.verdict, right.total_min)
                       or uses(scene, decision.route, item["closed"]))
            record("solver", name, raises(lambda: verify(scene, item["closed"], decision)),
                   applicable=matters)
        reference = json.dumps(dict(verdict=item["verdict"], total_min=item["total_min"]))
        accepted += v3.score(item, scene, "direct", reference)["correct"]
        for name, reply in scorer_mutants(item).items():
            record("scorer", name, not v3.score(item, scene, "direct", json.dumps(reply))["correct"])
    items = sum(1 for _ in json.loads((root / "manifest.json").read_bytes())["items"])
    result = dict(maps=items, reference_replies_accepted=accepted,
                  seconds=round(time.perf_counter() - started, 1), mutants=tally,
                  all_applicable_killed=all(r["killed"] == r["applicable"] for r in tally.values()))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    report = main(out=args.out)
    print(f"{report['maps']} maps, reference replies accepted {report['reference_replies_accepted']}"
          f"/{report['maps']}, {report['seconds']} s")
    for name, row in report["mutants"].items():
        extra = f", {row['equivalent']} equivalent" if row["equivalent"] else ""
        print(f"  {row['group']:6}  {name:40}  killed {row['killed']}/{row['applicable']}{extra}")
    if not report["all_applicable_killed"]:
        raise SystemExit("A mutant survived: a check failed to notice a broken pipeline.")
