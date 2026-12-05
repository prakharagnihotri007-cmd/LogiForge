"""Compare direct Groq answers and assisted routes on four reserved map pairs."""

import argparse
import base64
import json
import random
from io import BytesIO
from copy import deepcopy
from PIL import Image
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError

import networkx as nx

import assisted
from render_l7 import pixel_digest
from evaluate import DESIGN, summarize, topology
from generate import TIERS, generate_pair, generate_scene
from groq_trial import SETTINGS, call_groq, local_key
from run_l7 import FIXTURE
from trial_l7 import PROMPT, digest, score

ROOT = FIXTURE.parents[1] / "outputs" / "routing-comparison"
RESERVED = (
    (9131, 8, "flip", ("B0-T0",)),
    (9132, 8, "flip", ("B0-B1",)),
    (9133, 8, "same-verdict", ("B0-T0", "B1-T1")),
    (9134, 8, "harmless", ("B0-T0", "B1-B2")),
)
ARMS = ("direct", "assisted")


def save(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    Path(tmp.name).replace(path)


def as_bytes(value):
    return (json.dumps(value, indent=2) + "\n").encode()


def pixel_request_digest(request):
    normalized = deepcopy(request)
    for message in normalized["messages"]:
        for part in message["content"]:
            if part["type"] == "image_url":
                raw = base64.b64decode(part["image_url"]["url"].split(",", 1)[1], validate=True)
                with Image.open(BytesIO(raw)) as image:
                    part["image_url"]["url"] = "rgb-sha256:" + pixel_digest(image)
    return digest(as_bytes(normalized))


def freeze(root):
    previous = [topology(json.loads(FIXTURE.read_bytes()))]
    previous.extend(topology(generate_scene(0, t, "flip")) for t in TIERS)
    previous.extend(topology(generate_scene(s, t, c, omitted=o)) for s, t, c, o in DESIGN)
    items = []
    for n, (seed, tier, case, omitted) in enumerate(RESERVED, 1):
        graph = topology(generate_scene(seed, tier, case, omitted=omitted))
        if not nx.is_connected(graph) or any(nx.is_isomorphic(graph, g) for g in previous):
            raise ValueError("Reserved graph repeats a topology or is disconnected.")
        previous.append(graph)
        pair = f"p{n:02}"
        verified = generate_pair(
            seed, tier, case, root / pair, omitted=omitted, split="routing comparison"
        )
        for row in verified["maps"]:
            items.append(
                {
                    "id": pair + "/" + Path(row["file"]).stem,
                    "pair": pair,
                    "sha256": row["sha256"],
                    "verdict": row["verdict"],
                    "total_min": row["total_min"],
                }
            )
    jobs = [[item["id"], arm] for item in items for arm in ARMS]
    random.Random(9130).shuffle(jobs)
    manifest = {
        "items": items,
        "schedule": jobs,
        "settings": SETTINGS,
        "prompts": {"direct": PROMPT, "assisted": assisted.PROMPT},
    }
    path = root / "manifest.json"
    if path.exists() and json.loads(path.read_bytes()) != manifest:
        raise ValueError("Inputs differ from the frozen comparison.")
    if not path.exists():
        save(path, as_bytes(manifest))
    return manifest


def request_for(arm, image):
    if arm == "assisted":
        edges, bays, sheet = assisted.prepare_reading(image)
        return assisted.payload(sheet), (edges, bays)
    content = [
        {"type": "text", "text": PROMPT},
        {
            "type": "image_url",
            "image_url": {
                "url": "data:image/png;base64," + base64.b64encode(image).decode("ascii")
            },
        },
    ]
    return {**SETTINGS, "messages": [{"role": "user", "content": content}]}, None


def collect(path, request, key):
    for attempt in range(3):
        try:
            raw = call_groq(request, key)
        except HTTPError as exc:
            delay = (exc.headers or {}).get("Retry-After", "5")
            if (
                exc.code != 429
                or attempt == 2
                or not delay.replace(".", "", 1).isdigit()
                or float(delay) > 55
            ):
                raise
            time.sleep(float(delay) + 1)
        else:
            save(
                path,
                as_bytes(
                    {"request_sha256": digest(as_bytes(request)), "request_pixel_sha256": pixel_request_digest(request),
                     "response": json.loads(raw)}
                ),
            )
            return


def read_answer(path, request, geometry):
    record = json.loads(path.read_bytes())
    if (record["request_sha256"] != digest(as_bytes(request))
            and record.get("request_pixel_sha256") != pixel_request_digest(request)):
        raise ValueError(f"Request differs from saved evidence in {path}.")
    response = record["response"]
    if response["model"] != SETTINGS["model"]:
        raise ValueError("Unexpected returned model.")
    text = response["choices"][0]["message"].get("content") or ""
    if geometry is None:
        return text
    try:
        return json.dumps(assisted.route_transcription(*geometry, text))
    except (ValueError, TypeError):
        return "invalid visual transcription"


def compare(root, live=False):
    manifest = freeze(root)
    items = {item["id"]: item for item in manifest["items"]}
    readings = {arm: {} for arm in ARMS}
    key = None
    failure = None
    for item, arm in manifest["schedule"]:
        folder = root / item
        image = (folder / "public/map.png").read_bytes()
        if digest(image) != items[item]["sha256"]:
            raise ValueError("Map bytes changed.")
        request, geometry = request_for(arm, image)
        path = folder / (arm + ".json")
        if live and failure is None and not path.exists():
            key = key or local_key()
            try:
                collect(path, request, key)
            except (OSError, ValueError) as exc:
                failure = f"{arm} on {item}: {exc}"
        reference = {k: items[item][k] for k in ("verdict", "total_min")}
        readings[arm][item] = (
            score(read_answer(path, request, geometry), reference) if path.exists() else None
        )
    report = {
        "metrics": {arm: summarize(manifest["items"], readings[arm]) for arm in ARMS},
        "readings": readings,
        "manifest_sha256": digest((root / "manifest.json").read_bytes()),
    }
    yes = sum(item["verdict"] == "YES" for item in items.values())
    no = len(items) - yes
    report["verdict_baselines"] = {"always_yes": yes, "always_no": no,
                                   "majority": max(yes, no), "scheduled": len(items)}
    save(root / "report.json", as_bytes(report))
    if failure:
        raise ValueError(f"Saved partial comparison. Resume the same run after resolving {failure}")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "replay"))
    parser.add_argument("--out", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        if args.action == "freeze":
            print(f"Frozen {len(freeze(args.out)['items'])} maps.")
        else:
            print(json.dumps(compare(args.out, args.action == "run")["metrics"], indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Comparison error: {exc}\n")
