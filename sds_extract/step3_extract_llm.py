"""Step 3, Extract with the LLM, and the response cache for replay runs.

Modes: rules-only (no call), replay (cached responses only), live (call and store).
The cache key holds the document hash, model, prompt version and a hash of the full
prompt, so a replay never uses a response made for different input.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timezone

from .config import CACHE_DIR, LLM_ATTEMPTS, MODEL, PROMPT_FILE, PROMPT_VERSION, SCHEMA_FILE, THINKING_LEVEL
from .step2_locate import Region


class LLMError(Exception):
    pass


def build_prompt(regions: dict[str, Region]) -> str:
    template = PROMPT_FILE.read_text(encoding="utf-8")
    return (template
            .replace("[[HEADER]]", regions["header"].text)
            .replace("[[SECTION_1_1]]", regions["section_1_1"].text)
            .replace("[[SECTION_2_2]]", regions["section_2_2"].text))


def schema() -> dict:
    return json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))


def cache_file(doc_sha: str, prompt: str):
    prompt_sha = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12]
    return CACHE_DIR / f"{doc_sha[:12]}_{MODEL}_{PROMPT_VERSION}_{prompt_sha}.json"


def _call(prompt: str) -> dict:
    from dotenv import load_dotenv
    from google import genai
    from google.genai import types

    load_dotenv()
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise LLMError("GEMINI_API_KEY is not set; use --mode replay or rules-only, or add a key to .env")
    client = genai.Client(api_key=key)
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=schema(),
        thinking_config=types.ThinkingConfig(thinking_level=THINKING_LEVEL),
    )
    failures = []                                     # logged, so slow or flaky calls can be monitored
    for attempt in range(1, LLM_ATTEMPTS + 1):
        started = time.monotonic()
        try:
            resp = client.models.generate_content(model=MODEL, contents=prompt, config=config)
            usage = resp.usage_metadata
            return {
                "model": MODEL,
                "model_version": getattr(resp, "model_version", None),
                "prompt_version": PROMPT_VERSION,
                "thinking_level": THINKING_LEVEL,
                "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "seconds": round(time.monotonic() - started, 2),
                "attempt": attempt,
                "failed_attempts": failures,
                "tokens": {
                    "prompt": getattr(usage, "prompt_token_count", None),
                    "output": getattr(usage, "candidates_token_count", None),
                    "thinking": getattr(usage, "thoughts_token_count", None),
                },
                "response_text": resp.text,
            }
        except Exception as exc:                      # network, quota, server errors
            failures.append({"attempt": attempt, "seconds": round(time.monotonic() - started, 2),
                             "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
            time.sleep(2 ** attempt)
    raise LLMError(f"failed after {LLM_ATTEMPTS} attempts: {failures}")


def run(doc_sha: str, regions: dict[str, Region], mode: str) -> tuple[dict | None, dict]:
    """Return (parsed answer or None, call record for the log)."""
    if mode == "rules-only":
        return None, {"mode": mode}
    prompt = build_prompt(regions)
    path = cache_file(doc_sha, prompt)
    if mode == "replay":
        if not path.exists():
            raise LLMError(f"no cached response for this input: {path.name}")
        record = json.loads(path.read_text(encoding="utf-8"))
        record["cache"] = "hit"
    else:
        record = _call(prompt)
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
        record["cache"] = "written"
    record["cache_file"] = path.name
    try:
        answer = json.loads(record["response_text"])
    except (json.JSONDecodeError, TypeError) as exc:
        raise LLMError(f"response is not valid JSON: {exc}") from exc
    return answer, record
