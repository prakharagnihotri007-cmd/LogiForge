"""Freeze, run, or replay the topology-held-out warehouse pilot."""

import argparse
import json
import random
import time
from pathlib import Path
from tempfile import NamedTemporaryFile

import networkx as nx

from generate import TIERS, generate_pair, generate_scene
from groq_pair import first_reply
from groq_trial import SETTINGS, local_key, run_prepared
from run_l7 import FIXTURE
from trial_l7 import PROMPT, digest


DEFAULT = FIXTURE.parents[1] / "outputs" / "heldout-v1"
CONDITIONS = ("image", "no-image")
# Fixed before any model calls. Removing structural aisles changes the base graph.
DESIGN = (
    (300, 6, "flip", ("B1-T1",)),
    (300, 8, "flip", ("T1-T2",)),
    (301, 8, "same-verdict", ("B1-T1",)),
    (300, 8, "harmless", ("B1-T1", "B2-T2")),
)


def topology(scene):
    graph = nx.Graph()
    graph.add_nodes_from(scene["nodes"])
    graph.add_edges_from(edge["ends"] for edge in scene["aisles"])
    return graph


def freeze(root):
    # Ignore even the start/goal roles for this stricter structural overlap check.
    seen = [topology(json.loads(FIXTURE.read_bytes()))]
    seen.extend(topology(generate_scene(0, tier, "flip")) for tier in TIERS)
    items = []
    for number, (seed, tier, case, omitted) in enumerate(DESIGN, 1):
        pair = f"p{number:02}"
        graph = topology(generate_scene(seed, tier, case, omitted=omitted))
        if not nx.is_connected(graph) or any(nx.is_isomorphic(graph, old) for old in seen):
            raise ValueError(f"Disconnected or repeated topology: {pair}")
        seen.append(graph)
        validation = generate_pair(seed, tier, case, root / pair, omitted=omitted, split="held-out")
        for row in validation["maps"]:
            items.append({"id": f"{pair}/{Path(row['file']).stem}", "pair": pair, "case": case,
                          "sha256": row["sha256"], "verdict": row["verdict"], "total_min": row["total_min"]})
    schedule = [(row["id"], condition) for row in items for condition in CONDITIONS]
    random.Random(1206).shuffle(schedule)
    manifest = {"version": 1, "settings": SETTINGS, "prompt_sha256": digest(PROMPT.encode()),
                "items": items, "schedule": [list(job) for job in schedule]}
    path = root / "manifest.json"
    if path.exists():
        if json.loads(path.read_bytes()) != manifest:
            raise ValueError("Frozen manifest differs from regenerated inputs.")
    else:
        with path.open("x", encoding="utf-8") as out:
            json.dump(manifest, out, indent=2)
            out.write("\n")
    return manifest


def summarize(items, readings):
    def correct(row, field):
        reply = readings[row["id"]]
        return bool(reply and reply[field])

    pairs = sorted({row["pair"] for row in items})
    return {
        "scheduled_images": len(items), "scheduled_pairs": len(pairs),
        "received": sum(reply is not None for reply in readings.values()),
        "valid": sum(bool(reply and reply["reply_status"] == "valid") for reply in readings.values()),
        "exact_images": sum(correct(row, "exact_correct") for row in items),
        "verdicts_correct": sum(correct(row, "verdict_correct") for row in items),
        "exact_pairs": sum(all(correct(row, "exact_correct") for row in items if row["pair"] == pair)
                           for pair in pairs),
        "false_yes": sum(correct(row, "false_assurance") for row in items),
        "reference_no": sum(row["verdict"] == "NO" for row in items),
    }


def evaluate(root, *, live=False, submit=run_prepared, get_key=local_key):
    manifest = freeze(root)
    readings = {condition: {} for condition in CONDITIONS}
    key = None
    error = None
    for item, condition in manifest["schedule"]:
        trial = root / item
        reply = first_reply(trial, condition)
        if live and reply is None and error is None:
            if key is None:
                key = get_key()
            folder, attempt = submit(trial, key, condition=condition)
            for _ in range(2):
                if attempt.get("http_status") != 429:
                    break
                try:
                    delay = float(attempt.get("retry_after") or 5)
                except ValueError:
                    break
                if not 0 <= delay <= 55:
                    break
                time.sleep(delay + 1)
                folder, attempt = submit(trial, key, condition=condition)
            if attempt["status"] != "received":
                error = {"item": item, "condition": condition, "record": str(folder.relative_to(root)),
                         "status": attempt["status"], "http_status": attempt.get("http_status"),
                         "retry_after": attempt.get("retry_after")}
            else:
                reply = first_reply(trial, condition)
        if reply and reply["returned_model"] != SETTINGS["model"]:
            raise ValueError("Unexpected returned model ID in the held-out trial.")
        readings[condition][item] = reply
    items = manifest["items"]
    yes = sum(row["verdict"] == "YES" for row in items)
    report = {"metrics": {c: summarize(items, readings[c]) for c in CONDITIONS},
              "verdict_baselines": {"always_yes":yes,"always_no":len(items)-yes,
                                    "majority":max(yes,len(items)-yes),"scheduled":len(items)},
              "always_yes": {"verdicts_correct": yes, "scheduled_images": len(items),
                             "false_yes": len(items)-yes, "reference_no": len(items)-yes},
              "manifest_sha256": digest((root / "manifest.json").read_bytes()),
              "readings": readings}
    with NamedTemporaryFile("w", dir=root, encoding="utf-8", delete=False) as out:
        json.dump(report, out, indent=2)
        out.write("\n")
    Path(out.name).replace(root / "report.json")
    if error:
        raise ValueError(f"Stopped new requests; saved partial report. Resume after resolving {error}")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "replay"))
    parser.add_argument("--out", type=Path, default=DEFAULT)
    args = parser.parse_args()
    try:
        if args.action == "freeze":
            manifest = freeze(args.out)
            print(f"Frozen {len(manifest['items'])} images, {len(manifest['schedule'])} scheduled requests.")
        else:
            result = evaluate(args.out, live=args.action == "run")
            print(json.dumps(result["metrics"], indent=2))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Evaluation error: {exc}\n")
