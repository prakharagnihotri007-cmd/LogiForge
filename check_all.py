"""Run every offline check a judge needs and keep the evidence.

The script runs the test suite, rebuilds and validates the v3 study in a scratch folder,
replays every saved experiment without network access, runs the mutation check and lists
the failure cases of each saved v3 run. It writes outputs/validation/check-log.txt and
outputs/validation/metrics.json, and exits with an error if any step fails.
"""

import json
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path

OUT = Path("outputs/validation")
RUNS = Path("outputs/visual-study-v3/runs")


def steps(scratch):
    yield "Unit and regression tests", [sys.executable, "-m", "unittest", "-v"]
    yield "Rebuild and validate the 200-map v3 study", [
        sys.executable, "visual_study_v3.py", "freeze", "--out", str(scratch / "visual-study-v3")]
    yield "Rebuilt study is identical to the committed one", [
        sys.executable, "-c", "import json, sys; read = lambda p: json.loads(open(p, 'rb').read()); "
        f"sys.exit(read(r'{scratch / 'visual-study-v3' / 'manifest.json'}') != "
        "read('outputs/visual-study-v3/manifest.json'))"]
    yield "Mutation check over all v3 maps", [sys.executable, "mutation_check.py"]
    yield "Replay the original pilot", [sys.executable, "evaluate.py", "replay"]
    yield "Replay the routing comparison", [sys.executable, "compare_routing.py", "replay"]
    yield "Replay visual study v2", [sys.executable, "visual_study.py", "replay"]
    for run in sorted(p for p in RUNS.iterdir() if p.is_dir()):
        provider, model = run.name.split("--", 1)
        model = model.replace("--", "/")
        yield f"Replay v3 run {run.name}", [
            sys.executable, "visual_study_v3.py", "replay", "--provider", provider, "--model", model]
        yield f"Failure cases of {run.name}", [sys.executable, "failure_cases.py", str(run)]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    log, metrics = [], dict(python=platform.python_version(), platform=platform.platform(), steps=[])
    with tempfile.TemporaryDirectory() as tmp:
        for name, command in steps(Path(tmp)):
            started = time.perf_counter()
            done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace")
            seconds = round(time.perf_counter() - started, 1)
            status = "PASS" if done.returncode == 0 else "FAIL"
            metrics["steps"].append(dict(step=name, status=status, seconds=seconds,
                                         command=" ".join(Path(c).name if i == 0 else c
                                                          for i, c in enumerate(command)
                                                          ).replace(tmp, "<scratch>")))
            output = (done.stdout + done.stderr).strip()
            log += [f"== {status} {name} ({seconds} s)", f"$ {metrics['steps'][-1]['command']}", output, ""]
            print(f"{status}  {seconds:6.1f} s  {name}", flush=True)
    frozen = json.loads(Path("outputs/visual-study-v3/manifest.json").read_bytes())
    metrics["v3_maps"] = len(frozen["items"])
    metrics["v3_jobs_per_model"] = len(frozen["schedule"])
    mutation = json.loads((OUT / "mutation-report.json").read_bytes())
    metrics["mutants_killed"] = sum(r["killed"] for r in mutation["mutants"].values())
    metrics["mutants_applicable"] = sum(r["applicable"] for r in mutation["mutants"].values())
    metrics["all_passed"] = all(s["status"] == "PASS" for s in metrics["steps"])
    (OUT / "check-log.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    (OUT / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(f"{'All checks passed' if metrics['all_passed'] else 'Some checks failed'}; "
          f"evidence in {OUT.as_posix()}/check-log.txt and {OUT.as_posix()}/metrics.json")
    return 0 if metrics["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
