"""Generate one reproducible development pair on a small warehouse floor."""

import argparse
import json
import random
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from render_l7 import export_pair
from routing import solve
from trial_l7 import PROMPT, matches_saved_file, private_reference, publish_directory


CASES = ("flip", "same-verdict", "harmless")
TIERS = (5, 6, 8)


def generate_scene(seed, tier, case, *, omitted=(), cost_range=(1, 8)):
    if tier not in TIERS or case not in CASES:
        raise ValueError("Choose a supported junction count and closure case.")
    rng = random.Random(seed)
    columns = 4 if tier == 8 else 3
    left, right = rng.randint(98, 135), rng.randint(729, 766)
    top, bottom = rng.randint(170, 192), 377
    xs = [left]
    for i in range(1, columns-1):
        xs.append(left + (right-left)*i//(columns-1) + rng.randint(-18, 18))
    xs.append(right)
    nodes = {}
    edges = []

    def connect(a, b):
        edges.append({"id": f"{a}-{b}", "ends": [a,b], "minutes": 1})

    for i, x in enumerate(xs):
        nodes[f"B{i}"] = [x, bottom]
        if i:
            connect(f"B{i-1}", f"B{i}")
        if tier == 5 and i == 1:
            continue
        nodes[f"T{i}"] = [x, top]
        connect(f"B{i}", f"T{i}")
        if i:
            previous = 0 if tier == 5 else i-1
            connect(f"T{previous}", f"T{i}")
    if set(omitted) - {edge["id"] for edge in edges}:
        raise ValueError("Unknown aisle in topology specification.")
    edges = [edge for edge in edges if edge["id"] not in omitted]
    racks = [[a+48, top+47, b-48, bottom-47] for a,b in zip(xs, xs[1:])]
    start, goal = rng.sample(["B0", f"B{columns-1}"], 2)
    scene = {"lot": f"L{rng.randrange(100, 1000)}", "start": start, "goal": goal,
             "unload_min": rng.randint(2,7), "inspect_min": rng.randint(1,6),
             "allowance_min": 0, "nodes": list(nodes), "aisles": edges,
             "floor_plan": {"nodes": nodes, "racks": racks}}

    for _ in range(64):
        for edge in edges:
            edge["minutes"] = rng.randint(*cost_range)
        baseline = solve(scene, None)
        if baseline.total_min is None:
            raise ValueError("The omitted aisles disconnect Inspect from the cold room.")
        used = {frozenset(segment) for segment in zip(baseline.route, baseline.route[1:])}
        unused = [e["id"] for e in edges if frozenset(e["ends"]) not in used]
        times = {e["id"]: solve(scene, e["id"]).total_min for e in edges}
        if case == "harmless":
            # Both closures leave the very same certified fastest path available.
            candidates = list(combinations(unused, 2))
        else:
            reachable = [edge for edge, minutes in times.items() if minutes is not None]
            candidates = [(a,b) for a,b in combinations(reachable, 2) if times[a] != times[b]]
        if candidates:
            break
    else:
        raise ValueError("Could not sample the requested route relationship.")
    closures = list(rng.choice(candidates))
    rng.shuffle(closures)
    low, high = sorted(times[c] for c in closures)
    if case == "flip":
        limit = rng.randint(low, high-1)
    elif rng.choice([True, False]):
        limit = high + rng.randint(0,3)
    else:
        limit = low - rng.randint(1, min(3,low))
    scene.update(closures=closures, allowance_min=limit)
    return scene


def generate_pair(seed, tier, case, output, *, omitted=(), split="development"):
    scene = generate_scene(seed, tier, case, omitted=omitted)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as work:
        bundle = Path(work) / "pair"
        bundle.mkdir()
        archives = {f"{name}.png": output/name/"public/map.png" for name in ("map-a","map-b")}
        report = export_pair(scene, bundle, archives=archives)
        for row in report["maps"]:
            public = bundle / Path(row["file"]).stem / "public"
            public.mkdir(parents=True)
            (bundle / row["file"]).rename(public / "map.png")
            (public / "prompt.txt").write_bytes(PROMPT.encode())
            reference = private_reference(row, PROMPT.encode())
            if split != "development":
                reference["purpose"] = f"{split} evaluation"
            (public.parent / "reference.json").write_bytes((json.dumps(reference, indent=2)+"\n").encode())
        metadata = {"generator_version": 1, "seed": seed, "tier": tier, "case": case,
                    "split": split, "scene": scene}
        if omitted:
            metadata["omitted_aisles"] = list(omitted)
        (bundle / "scene.json").write_bytes((json.dumps(metadata, indent=2)+"\n").encode())
        if output.exists():
            for source in bundle.rglob("*"):
                if source.is_file():
                    saved = output / source.relative_to(bundle)
                    if not matches_saved_file(source, saved):
                        raise ValueError(f"Output already exists with different contents: {output}")
        else:
            publish_directory(bundle, output)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--tier", type=int, choices=TIERS, default=6)
    parser.add_argument("--case", choices=CASES, default="harmless")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    output = args.out or Path(__file__).resolve().parent / "outputs" / f"generated-{args.seed}-{args.tier}-{args.case}"
    try:
        report = generate_pair(args.seed, args.tier, args.case, output)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Generation failed: {error}\n")
    for row in report["maps"]:
        print(f"{row['file']}: close {row['closed_aisle']} -> {row['verdict']}, {row['total_min']} min")
    print(f"Verified pair: {output.resolve()}")
