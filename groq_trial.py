"""Send the verified L7 development item to Groq and save one scored attempt."""

import base64
import getpass
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import mkdtemp
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from trial_l7 import DEFAULT_TRIAL, digest, prepare, score


ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "qwen/qwen3.8-27b"
SETTINGS = {"model": MODEL, "temperature": 0, "max_completion_tokens": 1024,
            "response_format": {"type": "json_object"}}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def call_groq(payload, key):
    request = Request(ENDPOINT, data=json.dumps(payload).encode("utf-8"), headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json",
        "User-Agent": "LogiForge/1.0",
    })
    with build_opener(NoRedirect()).open(request, timeout=90) as response:
        return response.read()


def run(trial, key, send=call_groq, *, image_name="map-b.png", allowance_min=None):
    prepare(trial, image_name, allowance_min=allowance_min)
    return run_prepared(trial, key, send)


def run_prepared(trial, key, send=call_groq, *, condition="image"):
    if condition not in ("image", "no-image"):
        raise ValueError("Unknown evaluation condition.")
    ref = json.loads((trial / "reference.json").read_text(encoding="utf-8"))
    image = (trial / "public" / "map.png").read_bytes()
    prompt = (trial / "public" / "prompt.txt").read_bytes()
    if digest(image) != ref["image_sha256"] or digest(prompt) != ref["prompt_sha256"]:
        raise ValueError("Prepared inputs changed.")
    settings = SETTINGS
    content = [{"type": "text", "text": prompt.decode("utf-8")}]
    if condition == "image":
        content.append({"type": "image_url", "image_url": {
            "url": "data:image/png;base64," + base64.b64encode(image).decode("ascii")}})
    payload = {**settings, "messages": [{"role": "user", "content": content}]}
    started = datetime.now(timezone.utc)
    runs = trial / ("groq-runs" if condition == "image" else "groq-no-image-runs")
    runs.mkdir(exist_ok=True)
    folder = Path(mkdtemp(prefix=started.strftime("%Y%m%dT%H%M%SZ-"), dir=runs))
    report = {"purpose": ref["purpose"], "condition": condition, "started_utc": started.isoformat(),
              "settings": settings, "image_sha256": digest(image), "prompt_sha256": digest(prompt)}
    try:
        raw = send(payload, key)
        (folder / "response.json").write_bytes(raw)
        response = json.loads(raw)
        choice = response["choices"][0]
        text = choice["message"]["content"]
        if text is None:
            text = ""
        if not isinstance(text, str):
            raise ValueError("Unexpected assistant text format.")
        reply = text.encode("utf-8")
        (folder / "assistant.txt").write_bytes(reply)
        report.update(status="received", returned_model=response.get("model"),
                      response_id=response.get("id"), usage=response.get("usage"),
                      finish_reason=choice.get("finish_reason"), reply_sha256=digest(reply),
                      score=score(text, ref["reference"]))
    except HTTPError as exc:
        report.update(status="http_error", http_status=exc.code)
        if exc.code == 429:
            report["retry_after"] = exc.headers.get("Retry-After") if exc.headers else None
    except (OSError, ValueError, IndexError, KeyError, TypeError) as exc:
        report.update(status="error", error_type=type(exc).__name__)
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    (folder / "result.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
    return folder, report


def local_key(variable="GROQ_API_KEY"):
    if not re.fullmatch(r"(?:GROQ|OPENAI|ANTHROPIC|GEMINI)_API_KEY(?:_[A-Z0-9_]+)?", variable):
        raise ValueError("Use a provider API key variable name, optionally with a project suffix.")
    key = os.environ.get(variable, "").strip()
    env_file = Path(__file__).resolve().with_name(".env")
    if not key and env_file.is_file():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            name, sep, value = line.partition("=")
            if sep and name.strip() == variable:
                key = value.strip()
                if len(key) >= 2 and key[0] == key[-1] and key[0] in {"'", '"'}:
                    key = key[1:-1].strip()
                break
    if not key and sys.stdin.isatty():
        key = getpass.getpass(f"Paste the {variable} value here (hidden), then press Enter: ").strip()
    if not key:
        sys.exit(f"Set {variable} in the LogiForge .env file or use the hidden terminal prompt.")
    return key


if __name__ == "__main__":
    folder, result = run(DEFAULT_TRIAL, local_key())
    print("Trial record:", folder / "result.json")
    if result["status"] != "received":
        code = result.get("http_status")
        if code == 429:
            delay = result.get("retry_after")
            sys.exit(f"Groq rate limit reached. Wait {delay} seconds." if delay
                     else "Groq rate limit reached. Check your account limits before retrying.")
        if code in (401, 403, 404):
            sys.exit(f"Groq returned HTTP {code}. Check the key and model access in Groq Console.")
        sys.exit(f"Trial failed: {code or result.get('error_type')}. See the trial record.")
    print(json.dumps(result["score"], indent=2))
