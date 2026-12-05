"""Build and evaluate a balanced, seeded warehouse study with paired diagnostic controls."""

import argparse
import base64
import json
import random
from math import sqrt
import re
import time
from io import BytesIO
from pathlib import Path
from statistics import mean
from urllib.error import HTTPError

from PIL import Image, ImageDraw

from compare_routing import as_bytes, save, pixel_request_digest
from generate import generate_scene
from groq_trial import MODEL, SETTINGS, call_groq, local_key
from render import render_map
from render_l7 import pixel_digest
from routing import solve
from trial_l7 import digest, unique_fields
from validate import validate_geometry, validate_pixels, validate_readings, validate_twins
from verify import verify

ROOT = Path(__file__).resolve().parent / "outputs" / "visual-study-v2"
MODES = ("direct", "route", "reading", "graph", "guess", "missing-limit")
QUESTION = "Travel starts at Inspect and ends at Cold room. Aisles are bidirectional. Include unloading and inspection once. Equality meets the deadline. "
PROMPTS = {
    "direct": QUESTION + "Return JSON with verdict (YES or NO) and total_min (integer).",
    "route": QUESTION
    + "Work through the map. Return JSON with route (ordered junction IDs), closed (two endpoint IDs), travel_min, total_min, over_min (zero if on time), verdict, and a short calculation.",
    "graph": QUESTION
    + "Use the supplied graph. Return JSON with route (ordered junction IDs), closed (two endpoint IDs), travel_min, total_min, over_min, verdict, and a short calculation.",
    "reading": "Transcribe the image. Return JSON with closed (two junction IDs) and aisles (list of objects with ends as two junction IDs and minutes as integer). Include the closed aisle.",
    "guess": "The shipment is reachable. Without seeing the image, guess whether it meets the deadline. Choose YES or NO. Return JSON with verdict only.",
    "missing-limit": QUESTION
    + "Is there enough visible evidence to decide if the deadline is met? Return JSON with verdict YES, NO, or INSUFFICIENT_EVIDENCE if the deadline is absent.",
}


def make_set(root):
    root.mkdir(parents=True, exist_ok=True)
    items = []
    used_lots = set()
    for index in range(100):
        tier = (5, 6, 8)[index % 3]
        case = ("flip", "flip", "same-verdict", "harmless")[index % 4]
        seed = 20000 + index
        scene = generate_scene(seed, tier, case)
        while scene["lot"] in used_lots:
            seed += 100
            scene = generate_scene(seed, tier, case)
        used_lots.add(scene["lot"])
        scene["edition"] = 2
        if tier == 8:
            for edge in scene["aisles"]:
                edge["minutes"] *= 3
        totals = [solve(scene, c).total_min for c in scene["closures"]]
        if case == "flip":
            scene["allowance_min"] = min(totals)
        elif index % 8 in (2, 7):
            scene["allowance_min"] = max(totals)
        else:
            scene["allowance_min"] = min(totals) - 1
        # Reverse the last two same-verdict assignments while retaining balance.
        if index in (98, 99):
            scene["allowance_min"] = min(totals) - 1 if index == 98 else max(totals)
        pair = f"p{index+1:03}"
        images = []
        for letter, closed in zip("ab", scene["closures"]):
            image, labels = render_map(scene, closed)
            if tier == 8:
                # Bin IDs inside storage racks add realistic, irrelevant numeric text.
                draw = ImageDraw.Draw(image)
                for i, (left, top, right, bottom) in enumerate(scene["floor_plan"]["racks"]):
                    draw.text(
                        ((left + right) // 2, (top + bottom) // 2),
                        f"BIN {42+i}",
                        anchor="mm",
                        fill="#284c43",
                        stroke_width=1,
                        stroke_fill="#c6d5cd",
                    )
            validate_geometry(scene, closed, labels)
            validate_pixels(scene, closed, image)
            validate_readings(scene, closed, image)
            decision = solve(scene, closed)
            verify(scene, closed, decision)
            images.append(image)
            folder = root / pair
            folder.mkdir(exist_ok=True)
            path = folder / f"{letter}.png"
            if path.exists():
                with Image.open(path) as previous:
                    if pixel_digest(previous) != pixel_digest(image):
                        raise ValueError(f"Frozen raster changed: {path}")
            else:
                image.save(path)
            items.append(
                dict(
                    id=f"{pair}/{letter}",
                    pair=pair,
                    tier=tier,
                    seed=seed,
                    case=case,
                    closed=closed,
                    verdict=decision.verdict,
                    total_min=decision.total_min,
                    route=list(decision.route),
                    pixel_sha256=pixel_digest(image),
                )
            )
        validate_twins(scene, *images)
        persist(folder / "scene.json", scene)
    if sum(i["verdict"] == "YES" for i in items) != 100:
        raise ValueError("The study must contain 100 YES and 100 NO items.")
    probes = [i for i in items if i["pair"] in ("p001", "p002", "p003")]
    jobs = [[i["id"], m] for i in probes for m in MODES]
    random.Random(3301).shuffle(jobs)
    rest = [[i["id"], "direct"] for i in items if i not in probes]
    random.Random(3302).shuffle(rest)
    manifest = dict(items=items, schedule=jobs + rest, prompts=PROMPTS)
    persist(root / "manifest.json", manifest)
    return manifest


def persist(path, obj):
    if path.exists():
        if json.loads(path.read_bytes()) != obj:
            raise ValueError(f"Frozen file changed: {path}")
    else:
        save(path, as_bytes(obj))


def prepare(root, item, mode, model):
    scene = json.loads((root / item["pair"] / "scene.json").read_bytes())
    question = PROMPTS[mode]
    content = [{"type": "text", "text": question}]
    if mode == "graph":
        closed = next(a["ends"] for a in scene["aisles"] if a["id"] == item["closed"])
        graph = {
            k: scene[k]
            for k in ("start", "goal", "unload_min", "inspect_min", "allowance_min", "aisles")
        }
        graph["closed"] = closed
        content[0]["text"] += "\n" + json.dumps(graph)
    elif mode != "guess":
        path = (root / item["id"]).with_suffix(".png")
        with Image.open(path) as image:
            if pixel_digest(image) != item["pixel_sha256"]:
                raise ValueError("Frozen image changed.")
            data = path.read_bytes()
            if mode == "missing-limit":
                image = image.convert("RGB")
                ImageDraw.Draw(image).rectangle((600, 532, 857, 580), fill="#FCFBF6")
                out = BytesIO()
                image.save(out, format="PNG")
                data = out.getvalue()
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": "data:image/png;base64," + base64.b64encode(data).decode()},
            }
        )
    return {**SETTINGS, "model": model, "messages": [{"role": "user", "content": content}]}, scene


def classify(item, scene, mode, text):
    try:
        obj = json.loads(text, object_pairs_hook=unique_fields)
        if not isinstance(obj, dict):
            raise ValueError()
        edges = {tuple(sorted(a["ends"])): a["minutes"] for a in scene["aisles"]}
        closed = next(
            tuple(sorted(a["ends"])) for a in scene["aisles"] if a["id"] == item["closed"]
        )
        if mode == "guess":
            return obj.get("verdict") == item["verdict"], "forced verdict"
        if mode == "missing-limit":
            return obj.get("verdict") == "INSUFFICIENT_EVIDENCE", "missing deadline"
        if mode == "reading":
            if tuple(sorted(obj["closed"])) != closed:
                return False, "incorrect closure transcription"
            read = {tuple(sorted(a["ends"])): a["minutes"] for a in obj["aisles"]}
            ok = (
                read == edges
                and len(obj["aisles"]) == len(edges)
                and all(type(w) is int for w in read.values())
            )
            return ok, "correct" if ok else "aisle transcription mismatch"
        exact = (
            obj.get("verdict") == item["verdict"]
            and type(obj.get("total_min")) is int
            and obj["total_min"] == item["total_min"]
        )
        if mode == "direct":
            return exact, "correct" if exact else "cause unobserved"
        route = obj["route"]
        if (
            not isinstance(route, list)
            or not route
            or (route[0], route[-1]) != (scene["start"], scene["goal"])
        ):
            return False, "invalid route endpoints"
        path = [tuple(sorted(p)) for p in zip(route, route[1:])]
        if closed in path:
            return False, "route uses closed aisle"
        if any(p not in edges for p in path):
            return False, "nonexistent aisle"
        if tuple(sorted(obj["closed"])) != closed:
            return False, "incorrect closure transcription"
        travel = sum(edges[p] for p in path)
        if travel + scene["unload_min"] + scene["inspect_min"] != item["total_min"]:
            return False, "longer legal route"
        over = max(0, item["total_min"] - scene["allowance_min"])
        if any(
            type(obj.get(k)) is not int or obj[k] != v
            for k, v in (
                ("total_min", item["total_min"]),
                ("travel_min", travel),
                ("over_min", over),
            )
        ):
            return False, "reported arithmetic mismatch"
        if obj.get("verdict") not in ("YES", "NO"):
            return False, "correct route and times; noncanonical verdict wording"
        if not exact:
            return False, "deadline verdict mismatch"
        return True, "correct"
    except (ValueError, KeyError, TypeError, IndexError):
        return False, "invalid response"


def report(rows, manifest):
    tables = {}
    for mode in MODES:
        subset = [r for r in rows if r["mode"] == mode]
        groups = {}
        for r in subset:
            groups.setdefault(r["id"].split("/")[0], []).append(int(r["correct"]))
        values = list(groups.values())
        ci = None
        if len(values) >= 2 and all(len(v) == 2 for v in values):
            rng = random.Random(221)
            scores = [mean(x) for x in values]
            draws = sorted(
                sum(rng.choices(scores, k=len(scores))) / len(scores) for _ in range(1000)
            )
            ci = [round(draws[24], 3), round(draws[974], 3)]
        complete = [v for v in values if len(v) == 2]
        both = sum(all(v) for v in complete)
        interval = None
        if complete:
            n, z = len(complete), 1.959964
            p = both/n
            center = p + z*z/(2*n)
            radius = z*sqrt(p*(1-p)/n + z*z/(4*n*n))
            scale = 1 + z*z/n
            interval = [round(max(0,(center-radius)/scale),3), round(min(1,(center+radius)/scale),3)]
        tables[mode] = dict(
            received=len(subset),
            scheduled=sum(m == mode for _, m in manifest["schedule"]),
            correct=sum(r["correct"] for r in subset),
            pair_bootstrap_95=ci,
            complete_pairs=len(complete), exact_pairs=both, exact_pair_wilson_95=interval,
            tiers={
                str(t): [
                    sum(r["correct"] for r in subset if r["tier"] == t),
                    sum(r["tier"] == t for r in subset),
                ]
                for t in (5, 6, 8)
            },
        )
    direct = [r for r in rows if r["mode"] == "direct"]
    yes = sum(i["verdict"] == "YES" for i in manifest["items"])
    no = len(manifest["items"]) - yes
    return dict(
        metrics=tables,
        rows=rows,
        direct_verdicts=dict(
            received=len(direct),
            correct=sum(r["verdict_correct"] for r in direct),
            false_yes=sum(r["false_yes"] for r in direct),
            late_received=sum(r["reference_no"] for r in direct),
        ),
        baselines=dict(always_yes=yes, always_no=no, majority=max(yes, no), scheduled=yes + no),
    )


def run(root, model, live, key_name="GROQ_API_KEY"):
    if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(/[A-Za-z0-9_-][A-Za-z0-9_.-]*)?", model):
        raise ValueError("Invalid model identifier.")
    manifest = json.loads((root / "manifest.json").read_bytes())
    items = {i["id"]: i for i in manifest["items"]}
    folder = root / "runs" / model.replace("/", "--")
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    key = None
    failure = None
    for name, mode in manifest["schedule"]:
        item = items[name]
        path = folder / (name.replace("/", "-") + "-" + mode + ".json")
        if not path.exists() and (not live or failure):
            continue
        req, scene = prepare(root, item, mode, model)
        signature = digest(as_bytes(req))
        collecting = not path.exists()
        if collecting:
            key = key or local_key(key_name)
            try:
                for attempt in range(3):
                    try:
                        raw = call_groq(req, key)
                        break
                    except HTTPError as exc:
                        retry = (exc.headers or {}).get("Retry-After", "5")
                        if (
                            exc.code != 429
                            or attempt == 2
                            or not retry.replace(".", "", 1).isdigit()
                            or float(retry) > 55
                        ):
                            raise
                        time.sleep(float(retry) + 1)
                save(
                    path,
                    as_bytes(
                        {
                            "request_sha256": signature,
                            "request_pixel_sha256": pixel_request_digest(req),
                            "settings": {k: v for k, v in req.items() if k != "messages"},
                            "response": json.loads(raw),
                        }
                    ),
                )
            except (OSError, ValueError) as exc:
                failure = str(exc)
                if isinstance(exc, HTTPError):
                    headers = exc.headers or {}
                    limits = {k:headers[k] for k in ("Retry-After","x-ratelimit-limit-tokens",
                              "x-ratelimit-remaining-tokens","x-ratelimit-reset-tokens") if k in headers}
                    save(folder/"last-http-error.json",as_bytes(dict(job=[name,mode],http_status=exc.code,limits=limits)))
                continue
        record = json.loads(path.read_bytes())
        if (
            record["request_sha256"] != signature
            and record.get("request_pixel_sha256") != pixel_request_digest(req)
        ) or record["response"].get("model") != model:
            raise ValueError("Saved evidence differs from the scheduled request.")
        text = record["response"]["choices"][0]["message"].get("content") or ""
        correct, label = classify(item, scene, mode, text)
        row = dict(id=name, mode=mode, tier=item["tier"], correct=correct, observation=label)
        if mode == "direct":
            try:
                prediction = json.loads(text, object_pairs_hook=unique_fields)
                verdict = prediction.get("verdict") if isinstance(prediction, dict) else None
            except ValueError:
                verdict = None
            row.update(
                verdict_correct=verdict == item["verdict"],
                false_yes=verdict == "YES" and item["verdict"] == "NO",
                reference_no=item["verdict"] == "NO",
            )
        rows.append(row)
        if live and collecting:
            save(folder / "report.json", as_bytes(report(rows, manifest)))
    summary = report(rows, manifest)
    save(folder / "report.json", as_bytes(summary))
    print(
        json.dumps(
            {
                m: [v["correct"], v["received"], v["scheduled"]]
                for m, v in summary["metrics"].items()
            }
        )
    )
    if failure:
        raise ValueError("Collection paused; evidence saved. " + failure)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "replay"))
    parser.add_argument("--model", default=MODEL)
    parser.add_argument(
        "--key-name", default="GROQ_API_KEY", help="Name of a configured Groq project key in .env"
    )
    parser.add_argument("--out", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        if args.action == "freeze":
            print("Frozen", len(make_set(args.out)["items"]), "images")
        else:
            run(args.out, args.model, args.action == "run", args.key_name)
    except (OSError, ValueError) as exc:
        parser.exit(1, str(exc) + "\n")
