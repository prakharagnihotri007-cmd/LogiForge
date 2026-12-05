"""Export the browser's read-only view from verified benchmark artifacts."""

import json
import argparse
from shutil import copy2
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
sys.path.insert(0, str(ROOT))
from providers import json_text  # noqa: E402

MODES = ("direct", "route", "graph", "reading", "guess", "missing-limit", "scan")


def read(path):
    return json.loads(path.read_bytes())


def relative(path):
    return "../" + path.relative_to(ROOT).as_posix()


def map_item(scene, meta, row, png, key, pair, letter, answers):
    return dict(
        key=key,
        pair=pair,
        letter=letter,
        lot=scene["lot"],
        tier=len(scene["nodes"]),
        seed=meta.get("seed"),
        case=meta["case"],
        plan=scene["floor_plan"],
        start=scene["start"],
        goal=scene["goal"],
        aisles=scene["aisles"],
        closed=row["closed_aisle"],
        route=row["route"],
        total=row["total_min"],
        verdict=row["verdict"],
        limit=scene["allowance_min"],
        unload=scene["unload_min"],
        inspect=scene["inspect_min"],
        png=relative(png),
        answers=answers,
    )


def study_bundle(study, title):
    """One map list for a frozen study, with every saved reply and its scored observation."""
    reports = list(study.glob("runs/*/report.json"))
    scores = {p.parent.name: {(r["id"], r["mode"]): r for r in read(p)["rows"]} for p in reports}
    maps = []
    for item in read(study / "manifest.json")["items"]:
        pair, letter = item["id"].split("/")
        scene = read(study / pair / "scene.json")
        answers = []
        for model, rows in scores.items():
            for mode in MODES:
                r = rows.get((item["id"], mode))
                if not r:
                    continue
                record = read(study / "runs" / model / f"{pair}-{letter}-{mode}.json")
                raw = record.get("text")
                if raw is None:
                    raw = record["response"]["choices"][0]["message"]["content"]
                try:
                    pred = json.loads(json_text(raw or ""))
                except (ValueError, TypeError):
                    pred = None
                answers.append(dict(arm=mode, model=model.replace("--", "/", 1), pred=pred,
                                    exact=r["correct"], raw=raw, reason=r["observation"]))
        png = study / pair / f"{letter}.png"
        maps.append(map_item(scene, item, {**item, "closed_aisle": item["closed"]}, png,
                             item["id"], pair, letter, answers))
    return dict(
        name=title, maps=maps, metrics={},
        studies={p.parent.name: read(p)["metrics"] for p in reports},
        verdicts={p.parent.name: direct_verdicts(read(p)) for p in reports},
        baselines=read(study / "manifest.json").get("baselines"),
    )


def direct_verdicts(report):
    if "direct_verdicts" in report:
        return report["direct_verdicts"]
    direct = report["metrics"]["direct"]
    return dict(received=direct["received"], correct=direct["verdicts_correct"],
                false_yes=direct["false_yes"], late_received=direct["late_received"])


def bundle():
    data = {}
    for folder, title, arms in (
        ("routing-comparison", "Routing comparison", ("direct", "assisted")),
        ("heldout-v1", "Original pilot", ("image", "no-image")),
    ):
        root = OUT / folder
        report = read(root / "report.json")
        maps = []
        for pair in sorted(root.glob("p[0-9][0-9]")):
            meta = read(pair / "scene.json")
            for n, row in enumerate(read(pair / "validation.json")["maps"]):
                letter = "ab"[n]
                key = pair.name + "/map-" + letter
                answers = []
                for arm in arms:
                    r = report["readings"][arm][key]
                    if folder == "routing-comparison":
                        path = root / key / (arm + ".json")
                        reply = read(path)["response"]["choices"][0]["message"]["content"]
                    else:
                        path = (
                            root
                            / key
                            / ("groq-runs" if arm == "image" else "groq-no-image-runs")
                            / r["run"]
                            / "assistant.txt"
                        )
                        reply = path.read_text(encoding="utf8")
                    answers.append(
                        dict(arm=arm, pred=r["prediction"], exact=r["exact_correct"], raw=reply)
                    )
                maps.append(
                    map_item(
                        meta["scene"],
                        meta,
                        row,
                        root / key / "public/map.png",
                        key,
                        pair.name,
                        letter,
                        answers,
                    )
                )
        data[folder] = dict(name=title, maps=maps, metrics=report["metrics"])
    maps = []
    for name in ("l7", "generated-42-6-harmless", "generated-73-6-flip", "l7-same-verdict"):
        root = OUT / name
        if name.startswith("l7"):
            scene = read(ROOT / "fixtures/l7.json")
            same = name.endswith("same-verdict")
            if same:
                scene["allowance_min"] = 25
            meta = {"case": "same-verdict" if same else "flip"}
            report = read((root if same else OUT) / "l7-groq-pair.json")
            validation = read(OUT / "l7/validation.json")
        else:
            meta = read(root / "scene.json")
            scene = meta["scene"]
            report = read(root / "groq-pair.json")
            validation = read(root / "validation.json")
        for n, row in enumerate(validation["maps"]):
            letter = "ab"[n]
            r = report["map_" + letter]
            if name == "l7":
                trial = OUT / ("l7-development-twin-a" if n == 0 else "l7-development-trial")
            elif name == "l7-same-verdict":
                trial = root / ("twin-" + letter)
            else:
                trial = root / ("map-" + letter)
            raw = (trial / "groq-runs" / r["run"] / "assistant.txt").read_text(encoding="utf8")
            row = {**row, **r["reference"]}
            maps.append(
                map_item(
                    scene,
                    meta,
                    row,
                    trial / "public/map.png",
                    name + "/" + letter,
                    name,
                    letter,
                    [dict(arm="direct", pred=r["prediction"], exact=r["exact_correct"], raw=raw)],
                )
            )
    data["development"] = dict(name="Development fixtures", maps=maps, metrics={})
    for folder, title in (("visual-study-v2", "Balanced visual study (v2)"),
                          ("visual-study-v3", "Visual study v3")):
        study = OUT / folder
        if (study / "manifest.json").exists():
            data[folder] = study_bundle(study, title)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--site", type=Path, help="Copy a self-contained static site to this directory"
    )
    args = parser.parse_args()
    dest = Path(__file__).with_name("data.js")
    data = bundle()
    dest.write_text(
        "window.BENCHMARK = " + json.dumps(data, separators=(",", ":")) + ";\n", encoding="utf-8"
    )
    if args.site:
        args.site.mkdir(parents=True, exist_ok=True)
        for name in ("index.html", "style.css", "app.js", "data.js"):
            copy2(dest.with_name(name), args.site / name)
        for collection in data.values():
            for item in collection["maps"]:
                source = (dest.parent / item["png"]).resolve()
                target = args.site / source.relative_to(ROOT)
                target.parent.mkdir(parents=True, exist_ok=True)
                copy2(source, target)
        for name in (
            "walkthrough.mp4",
            "technical-note.pdf",
            "project-concept.pdf",
            "LogiForge-Team-OutLiers.pdf",
        ):
            (args.site / "submission").mkdir(exist_ok=True)
            copy2(ROOT / "submission" / name, args.site / "submission" / name)
