"""List every incorrect saved reply of a v3 run beside its verified answer, as Markdown."""

import argparse
import json
from pathlib import Path

import visual_study_v3 as v3
from providers import json_text


def short(text, limit=150):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def main(folder):
    report = json.loads((folder / "report.json").read_bytes())
    items = {i["id"]: i for i in json.loads((v3.ROOT / "manifest.json").read_bytes())["items"]}
    wrong = [r for r in report["rows"] if not r["correct"]]
    counts = {}
    for row in wrong:
        key = (row["mode"], row["observation"])
        counts[key] = counts.get(key, 0) + 1
    lines = [f"# Failure cases: {folder.name}", "",
             f"{len(wrong)} of {len(report['rows'])} received replies are scored incorrect. "
             "Each row gives the verified answer and the model's reply as saved.", "",
             "| Condition | Error label | Replies |", "| --- | --- | ---: |"]
    lines += [f"| {m} | {o} | {n} |" for (m, o), n in sorted(counts.items())]
    lines += ["", "| Map | Condition | Verified answer | Model reply | Label |",
              "| --- | --- | --- | --- | --- |"]
    for row in sorted(wrong, key=lambda r: (r["mode"], r["id"])):
        item = items[row["id"]]
        saved = json.loads((folder / f"{row['id'].replace('/', '-')}-{row['mode']}.json").read_bytes())
        answer = f"{item['verdict']}, {item['total_min']} min via {'→'.join(item['route'])}"
        if row["mode"] == "missing-limit":
            answer = "INSUFFICIENT_EVIDENCE"
        reply = short(json_text(saved["text"])).replace("|", "\\|")
        lines.append(f"| {row['id']} | {row['mode']} | {answer} | `{reply}` | {row['observation']} |")
    out = folder / "failure-cases.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out, len(wrong)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, nargs="?",
                        default=v3.ROOT / "runs" / "groq--qwen--qwen3.8-27b")
    path, n = main(parser.parse_args().run)
    print(f"{n} failure cases written to {path}")
