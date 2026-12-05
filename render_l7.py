"""Render, validate and export the verified L7 twin images."""

import argparse
import hashlib
import json
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from render import render_map
from routing import solve, validate_scene
from run_l7 import FIXTURE
from validate import validate_geometry, validate_pixels, validate_twins, validate_readings
from verify import verify


def pixel_digest(image):
    rgb = image.convert("RGB")
    return hashlib.sha256(struct.pack(">II", *rgb.size) + rgb.tobytes()).hexdigest()


def export_pair(scene, output, *, archives=None):
    validate_scene(scene)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    twins = []
    with TemporaryDirectory(dir=output) as staging:
        stage = Path(staging)
        for name, closed in zip(("map-a.png", "map-b.png"), scene["closures"], strict=True):
            decision = solve(scene, closed)
            verify(scene, closed, decision)
            image, labels = render_map(scene, closed)
            validate_geometry(scene, closed, labels)
            path = stage / name
            archived = (archives or {}).get(name)
            if archived is not None and archived.is_file():
                with Image.open(archived) as previous:
                    if pixel_digest(previous) != pixel_digest(image):
                        raise ValueError(f"Output already exists with different contents: {archived}")
                # Bind downstream evidence to the actual PNG originally shown to the model.
                path.write_bytes(archived.read_bytes())
            else:
                image.save(path, "PNG")
            with Image.open(path) as decoded:
                measurements = validate_pixels(scene, closed, decoded)
                validate_readings(scene, closed, decoded)
                twins.append(decoded.copy())
            rows.append({"file": name, "closed_aisle": closed, "verdict": decision.verdict,
                         "total_min": decision.total_min, "route": list(decision.route),
                         "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), **measurements})
        validate_twins(scene, *twins)
        report = {"lot": scene["lot"], "twin_check": "identical outside closure windows", "maps": rows}
        (stage / "validation.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
        for name in ("map-a.png", "map-b.png", "validation.json"):
            (stage / name).replace(output / name)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=FIXTURE.parents[1] / "outputs" / "l7")
    args = parser.parse_args()
    scene = json.loads(FIXTURE.read_text(encoding="utf-8"))
    result = export_pair(scene, args.out)
    for row in result["maps"]:
        print(f"{row['file']}: {row['verdict']}, {row['total_min']} min | {row['sha256']}")
    print(f"Verified twin images and validation.json in {args.out.resolve()}")
