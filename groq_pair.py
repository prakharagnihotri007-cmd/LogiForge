"""Complete the L7 development pair with one new request, or replay it offline."""

import argparse
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from generate import generate_pair
from groq_trial import SETTINGS, local_key, run_prepared
from trial_l7 import DEFAULT_TRIAL, prepare, replay


def first_reply(trial, condition="image"):
    ref = json.loads((trial / "reference.json").read_text(encoding="utf-8"))
    # Select by start time, never by correctness. Retain HTTP errors in the attempt log.
    runs = trial / ("groq-runs" if condition == "image" else "groq-no-image-runs")
    attempts = [(path, json.loads(path.read_text(encoding="utf-8")))
                for path in runs.glob("*/result.json")]
    for path, record in sorted(attempts, key=lambda item: (item[1]["started_utc"], item[0].name)):
        if record["status"] != "received":
            continue
        if (record.get("condition", "image") != condition or record["settings"] != SETTINGS
                or record["prompt_sha256"] != ref["prompt_sha256"]):
            raise ValueError(f"Trial settings or prompt mismatch in {path}")
        if record["image_sha256"] != ref["image_sha256"]:
            raise ValueError(f"Trial image mismatch in {path}")
        folder = path.parent
        raw = json.loads((folder / "response.json").read_bytes())
        text = raw["choices"][0]["message"]["content"] or ""
        reply = folder / "assistant.txt"
        checked = replay(trial, reply)
        if (raw.get("model") != record["returned_model"] or raw.get("id") != record["response_id"]
                or text.encode() != reply.read_bytes() or checked["reply_sha256"] != record["reply_sha256"]):
            raise ValueError(f"Archived Groq evidence mismatch in {folder}")
        return {"run": folder.name, "returned_model": raw["model"], "reference": ref["reference"],
                "prediction": checked["prediction"], "reply_status": checked["reply_status"],
                "verdict_correct": checked["verdict_correct"], "exact_correct": checked["exact_correct"],
                "false_assurance": checked["false_assurance"]}
    return None


def complete_pair(trial_b, *, same_verdict=False, generated=None, offline=False, submit=run_prepared, get_key=local_key):
    root = trial_b.parent
    if same_verdict:
        root = root / "l7-same-verdict"
        trial_a, trial_b = root / "twin-a", root / "twin-b"
    else:
        trial_a = root / "l7-development-twin-a"
    scene_options = {"allowance_min": 25} if same_verdict else {}
    inputs = [(trial_a, "map-a.png"), (trial_b, "map-b.png")]
    purpose = "L7 same-verdict development pair" if same_verdict else "L7 development pair"
    if generated is None:
        for trial, image_name in inputs:
            prepare(trial, image_name, **scene_options)
    else:
        root = Path(generated)
        metadata = json.loads((root / "scene.json").read_text(encoding="utf-8"))
        generate_pair(metadata["seed"], metadata["tier"], metadata["case"], root)
        inputs = [(root / "map-a", "map-a.png"), (root / "map-b", "map-b.png")]
        purpose = f"Generated development pair: seed {metadata['seed']}, tier {metadata['tier']}, {metadata['case']}"
    replies = [first_reply(trial) for trial, _ in inputs]
    if generated is None and not same_verdict and replies[1] is None:
        raise ValueError("The saved first-map Groq response is missing.")
    key = None
    for i, (trial, image_name) in enumerate(inputs):
        if replies[i] is None and not offline:
            if key is None:
                key = get_key()
            folder, record = submit(trial, key)
            if record["status"] != "received":
                raise ValueError(f"Groq call failed ({record.get('http_status', record['status'])}). See {folder}.")
            replies[i] = first_reply(trial)
    a, b = replies
    if (same_verdict or generated is not None) and (a is None or b is None):
        return {"status": "awaiting Groq replies", "map_a": a, "map_b": b}
    if a is None:
        return {"status": "awaiting 15-minute twin", "map_b": b}
    if a["returned_model"] != b["returned_model"]:
        raise ValueError("The returned model IDs differ across twins.")
    result = {
        "status": "complete", "purpose": purpose, "settings": SETTINGS,
        "map_a": a, "map_b": b,
        "exact_pairs": {"correct": int(a["exact_correct"] and b["exact_correct"]), "total": 1},
        "exact_images": {"correct": sum(row["exact_correct"] for row in (a,b)), "total": 2},
        "verdicts": {"correct": sum(row["verdict_correct"] for row in (a,b)), "total": 2},
        "false_assurances": {"count": sum(row["false_assurance"] for row in (a,b)),
                             "true_no": sum(row["reference"]["verdict"] == "NO" for row in (a,b))},
    }
    target = root / ("groq-pair.json" if generated is not None else "l7-groq-pair.json")
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent, delete=False) as tmp:
        json.dump(result, tmp, indent=2)
        tmp.write("\n")
    os.replace(tmp.name, target)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    cases = parser.add_mutually_exclusive_group()
    cases.add_argument("--same-verdict", action="store_true", help="Use the 25-minute development control.")
    cases.add_argument("--generated", type=Path, help="Evaluate a previously generated pair directory.")
    parser.add_argument("--offline", action="store_true", help="Read saved replies without contacting Groq.")
    args = parser.parse_args()
    try:
        print(json.dumps(complete_pair(DEFAULT_TRIAL, same_verdict=args.same_verdict,
                                       generated=args.generated, offline=args.offline), indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Pair trial error: {exc}\n")
