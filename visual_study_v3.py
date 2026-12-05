"""Freeze, run and replay the version 3 warehouse study for any configured model provider.

Version 3 corrects three design faults found in version 2, which stays frozen as history:
* deadlines no longer sit on one of the two totals, so echoing the printed limit stops scoring;
* every prompt that asks for a verdict names the YES/NO vocabulary;
* costs are drawn directly from wider ranges instead of tripled, and seeds remove aisles
  to give more than three base layouts.
It also scores scan-style copies of the diagnostic panel and runs against several providers.
"""

import argparse
import json
import random
import time
from io import BytesIO
from math import sqrt
from pathlib import Path

import networkx as nx
from PIL import Image, ImageDraw, ImageFont

from compare_routing import as_bytes, save
from generate import generate_scene
from groq_trial import local_key
from providers import DEFAULT_MODELS, PROVIDERS, RateLimited, json_text
from render import render_map
from render_l7 import pixel_digest
from routing import solve
from scan_controls import scan_style
from trial_l7 import digest
from validate import validate_geometry, validate_pixels, validate_readings, validate_twins
from verify import verify
from visual_study import classify, persist

ROOT = Path(__file__).resolve().parent / "outputs" / "visual-study-v3"
PAIRS = 100
PANEL = 15
MODES = ("direct", "route", "reading", "graph", "guess", "missing-limit", "scan")
COSTS = {5: (1, 9), 6: (2, 14), 8: (4, 29)}
REMOVABLE = {5: (0,), 6: (0, 1, 1), 8: (0, 1, 2)}
SCAN_ANGLES = (-3, -2, 2, 3)
LIMIT_BOX = (600, 532, 857, 580)
QUESTION = (
    "Travel starts at Inspect and ends at Cold room. Aisles are bidirectional. Include "
    "unloading and inspection once. Decide whether the pallet reaches the cold room within "
    "the displayed limit; arriving exactly at the limit meets it. "
)
ROUTE_FIELDS = (
    "route (ordered junction IDs), closed (the two junction IDs of the closed aisle), travel_min, "
    "total_min, over_min (0 if on time), verdict (YES or NO) and calculation (one short line)."
)
PROMPTS = {
    "direct": QUESTION + "Return only a JSON object with verdict (YES or NO) and total_min (integer).",
    "route": QUESTION + "Work through the map. Return only a JSON object with " + ROUTE_FIELDS,
    "graph": QUESTION + "Use the supplied graph instead of an image. Return only a JSON object with "
    + ROUTE_FIELDS,
    "reading": "Transcribe the image. Return only a JSON object with closed (the two junction IDs "
    "of the closed aisle) and aisles (a list of objects with ends as two junction IDs and minutes "
    "as an integer). Include the closed aisle.",
    "guess": "The shipment is reachable. Without seeing the image, guess whether it meets the "
    "deadline. Choose YES or NO. Return only a JSON object with verdict.",
    "missing-limit": QUESTION + "Is there enough visible evidence to decide whether the deadline "
    "is met? Return only a JSON object with verdict: YES, NO, or INSUFFICIENT_EVIDENCE if the "
    "limit is not shown.",
}
PROMPTS["scan"] = PROMPTS["direct"]
ROUTE_AND_TIME = {"correct", "correct route and times; noncanonical verdict wording",
                  "deadline verdict mismatch"}


def pair_spec(index):
    return (5, 6, 8)[index % 3], ("flip", "same-verdict", "flip", "harmless")[index % 4]


def draw_map(scene, closed):
    image, labels = render_map(scene, closed)
    draw = ImageDraw.Draw(image)
    for text, (left, top, right, bottom) in zip(scene.get("distractors", ()),
                                                 scene["floor_plan"]["racks"]):
        # Rack bin numbers are printed digits that are not travel times.
        draw.text(((left + right) // 2, (top + bottom) // 2), text, anchor="mm",
                  font=ImageFont.load_default(size=16), fill="#284c43", stroke_width=2,
                  stroke_fill="#dfe8e2")
    return image, labels


def check_map(scene, closed):
    image, labels = draw_map(scene, closed)
    validate_geometry(scene, closed, labels)
    validate_pixels(scene, closed, image)
    validate_readings(scene, closed, image)
    decision = solve(scene, closed)
    verify(scene, closed, decision)
    return image, decision


def choose_limit(rng, case, totals, polarity):
    low, high = sorted(totals)
    if case == "flip":
        return rng.randint(low, high - 1)
    if polarity == "YES":
        return high + rng.randint(0, 10)
    return low - rng.randint(1, min(10, low - 1))


def build_pair(index, polarity, used_lots):
    """Return the first valid seeded pair for this slot; every rejection is deterministic."""
    tier, case = pair_spec(index)
    for attempt in range(20):
        seed = 30000 + 20 * index + attempt
        rng = random.Random(seed * 7919 + 17)
        try:
            edges = [e["id"] for e in generate_scene(seed, tier, case)["aisles"]]
            omitted = tuple(sorted(rng.sample(edges, rng.choice(REMOVABLE[tier]))))
            scene = generate_scene(seed, tier, case, omitted=omitted, cost_range=COSTS[tier])
        except ValueError:
            continue
        graph = nx.Graph(e["ends"] for e in scene["aisles"])
        graph.add_nodes_from(scene["nodes"])
        if not nx.is_connected(graph) or scene["lot"] in used_lots:
            continue
        totals = [solve(scene, c).total_min for c in scene["closures"]]
        scene["allowance_min"] = choose_limit(rng, case, totals, polarity)
        scene["edition"] = 2
        if tier != 5:
            scene["distractors"] = [f"BIN {rng.randint(10, 59)}" for _ in scene["floor_plan"]["racks"]]
        try:
            checked = [check_map(scene, closed) for closed in scene["closures"]]
            validate_twins(scene, *(image for image, _ in checked))
        except ValueError:
            continue
        return seed, omitted, scene, checked
    raise ValueError(f"No valid layout for study slot {index}.")


def store_image(path, image):
    if path.exists():
        with Image.open(path) as previous:
            if pixel_digest(previous) != pixel_digest(image):
                raise ValueError(f"Frozen raster changed: {path}")
    else:
        image.save(path)


def make_set(root=ROOT):
    root.mkdir(parents=True, exist_ok=True)
    items, used_lots, nonflip = [], set(), 0
    for index in range(PAIRS):
        tier, case = pair_spec(index)
        polarity = None
        if case != "flip":
            polarity = "YES" if nonflip % 2 == 0 else "NO"
            nonflip += 1
        seed, omitted, scene, checked = build_pair(index, polarity, used_lots)
        used_lots.add(scene["lot"])
        pair = f"p{index + 1:03}"
        folder = root / pair
        folder.mkdir(exist_ok=True)
        for letter, closed, (image, decision) in zip("ab", scene["closures"], checked):
            store_image(folder / f"{letter}.png", image)
            item = dict(id=f"{pair}/{letter}", pair=pair, tier=tier, seed=seed, case=case,
                        omitted=list(omitted), closed=closed, verdict=decision.verdict,
                        total_min=decision.total_min, limit=scene["allowance_min"],
                        margin=scene["allowance_min"] - decision.total_min,
                        route=list(decision.route), pixel_sha256=pixel_digest(image))
            if index < PANEL:
                scan = scan_style(image, scene, closed, SCAN_ANGLES[index % 4])
                store_image(folder / f"{letter}-scan.png", scan)
                item.update(scan_rotation=SCAN_ANGLES[index % 4], scan_pixel_sha256=pixel_digest(scan))
            items.append(item)
        persist(folder / "scene.json", scene)
    yes = sum(i["verdict"] == "YES" for i in items)
    if yes * 2 != len(items):
        raise ValueError("The study must hold equal YES and NO items.")
    panel = [i for i in items if int(i["pair"][1:]) <= PANEL]
    jobs = [[i["id"], mode] for i in panel for mode in MODES]
    random.Random(3401).shuffle(jobs)
    rest = [[i["id"], "direct"] for i in items if i not in panel]
    random.Random(3402).shuffle(rest)
    manifest = dict(version=3, items=items, schedule=jobs + rest, prompts=PROMPTS,
                    baselines=baselines(items))
    persist(root / "manifest.json", manifest)
    return manifest


def baselines(items):
    yes = sum(i["verdict"] == "YES" for i in items)
    return dict(
        scheduled=len(items), always_yes=yes, always_no=len(items) - yes,
        majority=max(yes, len(items) - yes),
        # Answer YES with the printed limit as the total: exact only when arrival == limit.
        limit_echo_exact=sum(i["margin"] == 0 for i in items),
        distinct_layouts=len({(i["tier"], tuple(i["omitted"])) for i in items}),
    )


def job_inputs(root, item, mode):
    scene = json.loads((root / item["pair"] / "scene.json").read_bytes())
    text, png, image_sha = PROMPTS[mode], None, None
    if mode == "graph":
        graph = {k: scene[k] for k in ("start", "goal", "unload_min", "inspect_min",
                                        "allowance_min", "aisles")}
        graph["closed"] = next(a["ends"] for a in scene["aisles"] if a["id"] == item["closed"])
        text += "\n" + json.dumps(graph)
    elif mode != "guess":
        suffix, expected = ("-scan.png", item.get("scan_pixel_sha256")) if mode == "scan" else (
            ".png", item["pixel_sha256"])
        path = root / item["pair"] / (item["id"].split("/")[1] + suffix)
        with Image.open(path) as source:
            image = source.convert("RGB")
        if pixel_digest(image) != expected:
            raise ValueError(f"Frozen image changed: {path}")
        png = path.read_bytes()
        if mode == "missing-limit":
            ImageDraw.Draw(image).rectangle(LIMIT_BOX, fill="#FCFBF6")
            out = BytesIO()
            image.save(out, format="PNG")
            png = out.getvalue()
        image_sha = pixel_digest(image)
    return text, png, image_sha, scene


def job_digest(provider, settings, text, image_sha):
    return digest(as_bytes(dict(provider=provider, settings=settings, text=text,
                                image_rgb_sha256=image_sha)))


def score(item, scene, mode, text):
    text = json_text(text)
    correct, label = classify(item, scene, "direct" if mode == "scan" else mode, text)
    row = dict(id=item["id"], mode=mode, tier=item["tier"], correct=correct, observation=label)
    if mode in ("route", "graph"):
        row["route_and_time"] = label in ROUTE_AND_TIME
    if mode in ("direct", "scan"):
        try:
            reply = json.loads(text)
            verdict = reply.get("verdict") if isinstance(reply, dict) else None
        except ValueError:
            verdict = None
        row.update(verdict_correct=verdict == item["verdict"],
                   false_yes=verdict == "YES" and item["verdict"] == "NO",
                   reference_no=item["verdict"] == "NO")
    return row


def wilson(successes, n, z=1.959964):
    if not n:
        return None
    p = successes / n
    center, radius = p + z * z / (2 * n), z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    scale = 1 + z * z / n
    return [round(max(0, (center - radius) / scale), 3), round(min(1, (center + radius) / scale), 3)]


def report(rows, manifest, returned_models):
    tables = {}
    for mode in MODES:
        subset = [r for r in rows if r["mode"] == mode]
        pairs = {}
        for r in subset:
            pairs.setdefault(r["id"].split("/")[0], []).append(r["correct"])
        complete = [v for v in pairs.values() if len(v) == 2]
        both = sum(all(v) for v in complete)
        table = dict(
            received=len(subset), scheduled=sum(m == mode for _, m in manifest["schedule"]),
            correct=sum(r["correct"] for r in subset),
            correct_wilson_95=wilson(sum(r["correct"] for r in subset), len(subset)),
            complete_pairs=len(complete), exact_pairs=both,
            exact_pair_wilson_95=wilson(both, len(complete)),
            tiers={str(t): [sum(r["correct"] for r in subset if r["tier"] == t),
                            sum(r["tier"] == t for r in subset)] for t in (5, 6, 8)},
            observations={})
        for r in subset:
            table["observations"][r["observation"]] = table["observations"].get(r["observation"], 0) + 1
        if mode in ("route", "graph"):
            table["route_and_time"] = sum(r["route_and_time"] for r in subset)
        if mode in ("direct", "scan"):
            table.update(verdicts_correct=sum(r["verdict_correct"] for r in subset),
                         false_yes=sum(r["false_yes"] for r in subset),
                         late_received=sum(r["reference_no"] for r in subset))
        tables[mode] = table
    # Same items with the clean and the scan-style image, when both answers exist.
    by_job = {(r["id"], r["mode"]): r["correct"] for r in rows}
    shared = [i for i, m in by_job if m == "scan" and (i, "direct") in by_job]
    tables["scan"]["paired_with_direct"] = dict(
        items=len(shared), direct_correct=sum(by_job[(i, "direct")] for i in shared),
        scan_correct=sum(by_job[(i, "scan")] for i in shared))
    return dict(metrics=tables, rows=rows, baselines=manifest["baselines"],
                returned_models=sorted(returned_models))


def run_folder(root, provider, model):
    return root / "runs" / f"{provider}--{model.replace('/', '--')}"


def run(root=ROOT, provider="groq", model=None, live=False, key_name=None, send=None,
        sleep=time.sleep):
    if provider not in PROVIDERS:
        raise ValueError(f"Unknown provider {provider!r}; choose one of {sorted(PROVIDERS)}.")
    adapter = PROVIDERS[provider]
    model = model or DEFAULT_MODELS.get(provider)
    if not model:
        raise ValueError(f"Name the {provider} model with --model.")
    settings = adapter.settings(model)
    manifest = json.loads((root / "manifest.json").read_bytes())
    items = {i["id"]: i for i in manifest["items"]}
    folder = run_folder(root, provider, model)
    folder.mkdir(parents=True, exist_ok=True)
    rows, returned, key, failure = [], set(), None, None
    for name, mode in manifest["schedule"]:
        item = items[name]
        path = folder / f"{name.replace('/', '-')}-{mode}.json"
        if not path.exists() and (not live or failure):
            continue
        text, png, image_sha, scene = job_inputs(root, item, mode)
        signature = job_digest(provider, settings, text, image_sha)
        if not path.exists():
            key = key or local_key(key_name or adapter.key_variable)
            try:
                for attempt in range(3):
                    try:
                        raw = (send or adapter.send)(model, settings, text, png, key)
                        break
                    except RateLimited as exc:
                        if attempt == 2 or exc.retry_after is None or exc.retry_after > 60:
                            raise
                        sleep(exc.retry_after + 1)
            except (RateLimited, OSError, ValueError) as exc:
                failure = f"{name} {mode}: {type(exc).__name__}: {exc}"
                save(folder / "last-error.json", as_bytes(dict(job=[name, mode], error=failure)))
                continue
            reply, returned_model, stop = adapter.extract(raw)
            save(path, as_bytes(dict(provider=provider, model=model, job_sha256=signature,
                                     settings=settings, returned_model=returned_model,
                                     stop=stop, text=reply, response=raw)))
        record = json.loads(path.read_bytes())
        if (record["job_sha256"] != signature or record["settings"] != settings
                or adapter.extract(record["response"])[0] != record["text"]):
            raise ValueError(f"Saved evidence differs from the scheduled request: {path}")
        returned.add(record["returned_model"] or "unreported")
        rows.append(score(item, scene, mode, record["text"]))
    summary = report(rows, manifest, returned)
    save(folder / "report.json", as_bytes(summary))
    if failure:
        raise ValueError("Collection paused; received evidence is saved. " + failure)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("action", choices=("freeze", "run", "replay"))
    parser.add_argument("--provider", default="groq", choices=sorted(PROVIDERS))
    parser.add_argument("--model", help="Model ID; defaults exist for groq and anthropic only")
    parser.add_argument("--key-name", help="Environment or .env variable holding the API key")
    parser.add_argument("--out", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        if args.action == "freeze":
            manifest = make_set(args.out)
            print(f"Frozen {len(manifest['items'])} images, {len(manifest['schedule'])} jobs per model.")
            print(json.dumps(manifest["baselines"]))
        else:
            result = run(args.out, args.provider, args.model, args.action == "run", args.key_name)
            print(json.dumps({m: [v["correct"], v["received"], v["scheduled"]]
                              for m, v in result["metrics"].items()}))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Study error: {exc}\n")
