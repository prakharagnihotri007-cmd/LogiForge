"""Send one text-plus-image question to a multimodal model and return its raw reply.

Each adapter has the same contract:
    settings(model)                     -> request settings saved with the evidence
    send(model, settings, text, png, key) -> raw provider response as a JSON-safe dict
    extract(raw)                        -> (assistant text, returned model ID, stop note)

The benchmark scores the text that `extract` returns, so a replay can rebuild every score
from the archived raw response without contacting the provider.
"""

import base64
import json
from urllib.error import HTTPError
from urllib.request import Request, build_opener

from groq_trial import NoRedirect

TIMEOUT = 180


class RateLimited(Exception):
    """The provider throttled the request; `retry_after` is in seconds when it was given."""

    def __init__(self, retry_after=None, detail=""):
        super().__init__(detail or "rate limited")
        self.retry_after = retry_after


def post_json(url, payload, headers):
    request = Request(url, data=json.dumps(payload).encode("utf-8"), headers={
        "Content-Type": "application/json", "User-Agent": "LogiForge/3.0", **headers})
    try:
        with build_opener(NoRedirect()).open(request, timeout=TIMEOUT) as response:
            return json.loads(response.read())
    except HTTPError as exc:
        if exc.code == 429:
            retry = (exc.headers or {}).get("Retry-After")
            try:
                retry = float(retry) if retry is not None else None
            except ValueError:
                retry = None
            raise RateLimited(retry, f"HTTP 429 from {url.split('/')[2]}") from None
        raise


def data_url(png):
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


class ChatCompletions:
    """OpenAI-style chat completions (Groq and OpenAI)."""

    def __init__(self, name, endpoint, key_variable, base_settings):
        self.name, self.endpoint, self.key_variable = name, endpoint, key_variable
        self.base_settings = base_settings

    def settings(self, model):
        return {"model": model, **self.base_settings}

    def send(self, model, settings, text, png, key, post=post_json):
        content = [{"type": "text", "text": text}]
        if png is not None:
            content.append({"type": "image_url", "image_url": {"url": data_url(png)}})
        payload = {**settings, "messages": [{"role": "user", "content": content}]}
        return post(self.endpoint, payload, {"Authorization": "Bearer " + key})

    @staticmethod
    def extract(raw):
        choice = raw["choices"][0]
        return choice["message"].get("content") or "", raw.get("model"), choice.get("finish_reason")


class Gemini:
    name = "gemini"
    key_variable = "GEMINI_API_KEY"
    endpoint = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def settings(self, model):
        return {"model": model, "generationConfig": {
            "responseMimeType": "application/json", "temperature": 0, "maxOutputTokens": 8192}}

    def send(self, model, settings, text, png, key, post=post_json):
        parts = [{"text": text}]
        if png is not None:
            parts.append({"inline_data": {"mime_type": "image/png",
                                          "data": base64.b64encode(png).decode("ascii")}})
        payload = {"contents": [{"role": "user", "parts": parts}],
                   "generationConfig": settings["generationConfig"]}
        return post(self.endpoint.format(model=model), payload, {"x-goog-api-key": key})

    @staticmethod
    def extract(raw):
        candidates = raw.get("candidates") or []
        if not candidates:
            return "", raw.get("modelVersion"), "no candidate"
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        return text, raw.get("modelVersion"), candidates[0].get("finishReason")


class Anthropic:
    """Claude through the official Anthropic Python SDK (installed only for live runs)."""

    name = "anthropic"
    key_variable = "ANTHROPIC_API_KEY"

    def settings(self, model):
        # Current Claude models reject sampling parameters and always think adaptively;
        # effort is the documented depth control. No refusal fallback: a benchmark must
        # score the model it names, so a refusal is recorded as a non-answer.
        return {"model": model, "max_tokens": 16000, "output_config": {"effort": "high"}}

    def send(self, model, settings, text, png, key, client=None):
        import anthropic

        client = client or anthropic.Anthropic(api_key=key, max_retries=2)
        content = []
        if png is not None:
            content.append({"type": "image", "source": {
                "type": "base64", "media_type": "image/png",
                "data": base64.standard_b64encode(png).decode("ascii")}})
        content.append({"type": "text", "text": text})
        try:
            response = client.messages.create(
                **settings, messages=[{"role": "user", "content": content}])
        except anthropic.RateLimitError as exc:
            retry = exc.response.headers.get("retry-after") if exc.response is not None else None
            try:
                retry = float(retry) if retry is not None else None
            except ValueError:
                retry = None
            raise RateLimited(retry, "Anthropic rate limit") from None
        return response.to_dict()

    @staticmethod
    def extract(raw):
        if raw.get("stop_reason") == "refusal":
            return "", raw.get("model"), "refusal"
        text = "".join(b.get("text", "") for b in raw.get("content", []) if b.get("type") == "text")
        return text, raw.get("model"), raw.get("stop_reason")


PROVIDERS = {
    "groq": ChatCompletions(
        "groq", "https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY",
        {"temperature": 0, "max_completion_tokens": 1024, "response_format": {"type": "json_object"}}),
    "openai": ChatCompletions(
        # Reasoning models reject a custom temperature, so none is sent.
        "openai", "https://api.openai.com/v1/chat/completions", "OPENAI_API_KEY",
        {"max_completion_tokens": 16000, "response_format": {"type": "json_object"}}),
    "anthropic": Anthropic(),
    "gemini": Gemini(),
}
DEFAULT_MODELS = {"groq": "qwen/qwen3.8-27b", "anthropic": "claude-opus-5-5"}


def json_text(text):
    """Remove one surrounding Markdown code fence so every provider is parsed alike."""
    stripped = text.strip()
    if stripped.startswith("```") and stripped.endswith("```") and stripped.count("```") == 2:
        stripped = stripped[3:-3]
        first, _, rest = stripped.partition("\n")
        stripped = rest if first.strip().lower() in ("", "json") else stripped
    return stripped.strip()
