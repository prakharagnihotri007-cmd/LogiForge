"""Prepare the first blind development item and score response text offline."""

import argparse
import hashlib
import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from render_l7 import export_pair
from run_l7 import FIXTURE


DEFAULT_TRIAL = FIXTURE.parents[1] / "outputs" / "l7-development-trial"
PROMPT = (
    "Use the warehouse map to find the minimum total minutes from the start of "
    "unloading until the pallet enters the cold room. Travel starts at Inspect. "
    "Aisles are bidirectional. Follow only open aisles and include unloading and "
    "inspection once each. Does the total meet the displayed limit? Equality qualifies. "
    "Return only a JSON object with two fields: verdict and total_min. Use YES or NO "
    "and a nonnegative integer for a reachable destination. If no route exists, use "
    "UNREACHABLE and null.\n"
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def matches_saved_file(source, saved):
    if not saved.is_file():
        return False
    if source.suffix == ".json":
        return json.loads(source.read_bytes()) == json.loads(saved.read_bytes())
    return source.read_bytes() == saved.read_bytes()


def publish_directory(staged, target):
    # Windows scanners can transiently hold a handle on a newly written PNG.
    for delay in (0.05, 0.1, 0.2, 0.4, 0.8, None):
        try:
            staged.rename(target)
            return
        except PermissionError as error:
            if getattr(error, "winerror", None) not in (5, 32) or target.exists() or delay is None:
                raise
            time.sleep(delay)


def private_reference(row, prompt):
    return {
        "purpose": "single-image development trial",
        "image_sha256": row["sha256"],
        "prompt_sha256": digest(prompt),
        "reference": {"verdict": row["verdict"], "total_min": row["total_min"]},
        "route": row["route"],
    }


def prepare(target, image_name="map-b.png", *, allowance_min=None):
    if image_name not in {"map-a.png", "map-b.png"}:
        raise ValueError("Select map-a.png or map-b.png.")
    scene = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if allowance_min is not None:
        scene["allowance_min"] = allowance_min
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as work:
        work = Path(work)
        # Regenerate and independently validate both twins before selecting one.
        export = work / "export"
        pair = export_pair(scene, export, archives={image_name: target/"public/map.png"})
        row = next(item for item in pair["maps"] if item["file"] == image_name)
        image = (export / row["file"]).read_bytes()
        if digest(image) != row["sha256"]:
            raise ValueError("Exported PNG does not match its validation record.")
        bundle = work / "trial"
        public = bundle / "public"
        public.mkdir(parents=True)
        (public / "map.png").write_bytes(image)
        prompt = PROMPT.encode("utf-8")
        (public / "prompt.txt").write_bytes(prompt)
        private = private_reference(row, prompt)
        (bundle / "reference.json").write_text(json.dumps(private, indent=2)+"\n", encoding="utf-8")
        if target.exists():
            # A rerun may coexist with separately saved trial evidence. Never overwrite it.
            for path in (public / "map.png", public / "prompt.txt", bundle / "reference.json"):
                existing = target / path.relative_to(bundle)
                if not matches_saved_file(path, existing):
                    raise ValueError("Existing trial differs from this build. Use a fresh --dir.")
            if {f.name for f in (target / "public").iterdir()} != {"map.png", "prompt.txt"}:
                raise ValueError("Unexpected files in public trial folder. Use a fresh --dir.")
        else:
            publish_directory(bundle, target)


def unique_fields(pairs):
    fields = {}
    for field, value in pairs:
        if field in fields:
            raise ValueError("Duplicate reply field.")
        fields[field] = value
    return fields


def score(text, reference):
    parsed = None
    status = "missing" if not text.strip() else "invalid"
    if status != "missing":
        try:
            obj = json.loads(text, object_pairs_hook=unique_fields)
            if isinstance(obj, dict) and set(obj) == {"verdict", "total_min"}:
                verdict, minutes = obj["verdict"], obj["total_min"]
                reachable = verdict in ("YES", "NO") and type(minutes) is int and minutes >= 0
                if reachable or (verdict == "UNREACHABLE" and minutes is None):
                    parsed = obj
                    status = "valid"
        except ValueError:
            pass
    return {
        "reply_status": status,
        "prediction": parsed,
        "verdict_correct": parsed is not None and parsed["verdict"] == reference["verdict"],
        "exact_correct": parsed == reference,
        "false_assurance": reference["verdict"] == "NO" and parsed is not None and parsed["verdict"] == "YES",
    }


def replay(target, reply_path):
    record = json.loads((target / "reference.json").read_text(encoding="utf-8"))
    for filename, field in (("map.png", "image_sha256"), ("prompt.txt", "prompt_sha256")):
        if digest((target / "public" / filename).read_bytes()) != record[field]:
            raise ValueError(f"Prepared input changed: {filename}.")
    raw = reply_path.read_bytes()
    return {
        "mode": "offline replay of supplied assistant text",
        "image_sha256": record["image_sha256"],
        "prompt_sha256": record["prompt_sha256"],
        "reply_sha256": digest(raw),
        **score(raw.decode("utf-8-sig"), record["reference"]),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_cmd = commands.add_parser("prepare")
    prepare_cmd.add_argument("--dir", type=Path, default=DEFAULT_TRIAL)
    replay_cmd = commands.add_parser("replay")
    replay_cmd.add_argument("--dir", type=Path, default=DEFAULT_TRIAL)
    replay_cmd.add_argument("--reply", type=Path, required=True, help="File with the exact assistant response text.")
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            prepare(args.dir)
            print(f"Prepared one verified map and prompt in {(args.dir / 'public').resolve()}")
            print("No model request was sent.")
        else:
            print(json.dumps(replay(args.dir, args.reply), indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Trial error: {exc}\n")
