"""Google Gemini (free-tier friendly): the brain (triage, doctor voice commands) and the ears
(speech-to-text with automatic language detection). Called over REST with httpx, no extra SDK.

Structured output uses Gemini's `responseSchema` (an OpenAPI subset), converted from our JSON schemas.
"""

from __future__ import annotations

import asyncio
import time
import base64
import json
import logging
import mimetypes
import os
from pathlib import Path
from typing import Any

import httpx

from . import config

log = logging.getLogger(__name__)
BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiError(Exception):
    pass


class GeminiBusy(GeminiError):
    """The free-tier request limit was hit and did not clear after a short wait."""


MAX_WAIT_SECONDS = 4.0   # a farmer is waiting: for a longer limit, go straight to the next model


def _retry_delay(body: dict[str, Any]) -> float | None:
    for d in (body.get("error") or {}).get("details") or []:
        if str(d.get("@type", "")).endswith("RetryInfo") and str(d.get("retryDelay", "")).endswith("s"):
            try:
                return float(d["retryDelay"][:-1])
            except ValueError:
                return None
    return None


def enabled() -> bool:
    return bool(config.GEMINI_API_KEY)


def to_gemini_schema(s: dict[str, Any]) -> dict[str, Any]:
    """JSON Schema -> Gemini responseSchema: upper-case types, no additionalProperties/title/default/bounds."""
    out: dict[str, Any] = {}
    t = s.get("type")
    if t:
        out["type"] = t.upper()
    if "enum" in s:
        out["type"] = "STRING"
        out["enum"] = [str(v) for v in s["enum"]]
    if "properties" in s:
        out["properties"] = {k: to_gemini_schema(v) for k, v in s["properties"].items()}
        out["required"] = list(s.get("required", s["properties"].keys()))
        out["propertyOrdering"] = list(s["properties"].keys())
    if "items" in s:
        out["items"] = to_gemini_schema(s["items"])
    if "description" in s:
        out["description"] = s["description"]
    return out


def image_part(path: Path) -> dict[str, Any] | None:
    mt = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    if mt not in {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"}:
        return None
    return {"inlineData": {"mimeType": mt, "data": base64.standard_b64encode(path.read_bytes()).decode()}}


AUDIO_TYPES = {".wav": "audio/wav", ".ogg": "audio/ogg", ".mp3": "audio/mp3", ".flac": "audio/flac",
               ".aac": "audio/aac", ".m4a": "audio/aac", ".webm": "audio/webm", ".aiff": "audio/aiff"}


def audio_part(path: Path) -> dict[str, Any]:
    mt = AUDIO_TYPES.get(path.suffix.lower(), "audio/wav")
    return {"inlineData": {"mimeType": mt, "data": base64.standard_b64encode(path.read_bytes()).decode()}}


OVERLOADED = {500, 502, 503, 504}   # Google is busy ("high demand"): retry, then try the lighter model


_good_key = 0   # index of the key that worked last; a used-up key is skipped until the server restarts
KEY_PROBLEM = {401, 403, 429}


async def _post(model: str, body: dict[str, Any], timeout: float) -> httpx.Response:
    """One request, with the first key that is not used up. 429 (limit reached), 401/403 (key refused):
    the next backup key is tried straight away, so the farmer does not wait for a limit to clear."""
    global _good_key
    keys = config.gemini_keys()
    r = None
    for i in range(len(keys)):
        idx = (_good_key + i) % len(keys)
        try:
            async with httpx.AsyncClient() as client:
                r = await client.post(f"{BASE}/{model}:generateContent", json=body, timeout=timeout,
                                      headers={"x-goog-api-key": keys[idx]})
        except httpx.HTTPError as e:   # timeouts often have an empty message, so name the error type
            raise GeminiError(f"network: {type(e).__name__} {e}".strip()) from e
        if r.status_code not in KEY_PROBLEM or i == len(keys) - 1:
            if r.status_code not in KEY_PROBLEM:
                _good_key = idx
            return r
        log.warning("Gemini key %d of %d answered %s; trying the next key", idx + 1, len(keys), r.status_code)
    return r  # type: ignore[return-value]


def _no_thinking_support(r: httpx.Response) -> bool:
    return r.status_code == 400 and "thinking" in r.text.lower()


async def _post_with_fallback(body: dict[str, Any], timeout: float) -> httpx.Response:
    """Main model, retried once; then the fallback model (Flash-Lite). 429 = our free-tier limit,
    5xx = Google overloaded, timeout/network = Google too slow. All of these are temporary, so they end in
    GeminiBusy (the farmer hears "busy, speak again") rather than a hand-off to the vet."""
    models = [config.GEMINI_MODEL]
    for m in (config.GEMINI_FALLBACK_MODEL or "").split(","):
        if m.strip() and m.strip() not in models:
            models.append(m.strip())
    last = ""
    # Google's "high demand" comes and goes within seconds: after every model has refused once, go round
    # once more (only 503s, not used-up keys), within about 35 seconds in all
    start = time.monotonic()
    first_round = list(models)
    models = first_round + first_round
    for i, model in enumerate(models):
        if i >= len(first_round):
            if os.getenv("ANTHROPIC_API_KEY"):
                break   # Claude is the next backup: no need to keep the farmer waiting for a second round
            if "overloaded" not in last and "network" not in last:
                break   # a used-up key does not come back in seconds
            if time.monotonic() - start > 35:
                break
            if i == len(first_round):
                await asyncio.sleep(1.5)
        mbody = body
        for attempt in range(2):
            try:
                r = await _post(model, mbody, timeout)
                if _no_thinking_support(r):   # this model has no such thinking level: use its default
                    mbody = {**body, "generationConfig": {k: v for k, v in body["generationConfig"].items()
                                                          if k != "thinkingConfig"}}
                    r = await _post(model, mbody, timeout)
            except GeminiError as e:   # timed out or unreachable: don't wait again, try the next model
                last = f"{model} {e}"
                break
            if r.status_code not in OVERLOADED and r.status_code != 429:
                if r.status_code >= 400:
                    raise GeminiError(f"api {r.status_code} ({model}): {r.text[:300]}")
                return r
            if r.status_code == 429:
                try:
                    delay = _retry_delay(r.json())
                except ValueError:
                    delay = None
                delay = 2.0 if delay is None else delay
                last = f"free-tier limit reached on {model} (retry in {delay:.0f}s)"
            else:   # Google overloaded: another model answers sooner than waiting for this one
                last = f"{model} overloaded ({r.status_code})"
                if model != models[-1]:
                    break
                delay = 2.0
            if attempt == 1 or delay > MAX_WAIT_SECONDS:
                break   # give up on this model; try the next one
            log.warning("Gemini: %s; waiting %.0fs and retrying", last, delay)
            await asyncio.sleep(delay + 0.5)
        log.warning("Gemini: %s; switching model" if model != models[-1] else "Gemini: %s", last)
    raise GeminiBusy(last)


async def generate_json(system: str, parts: list[dict[str, Any]], schema: dict[str, Any],
                        temperature: float = 0.2, timeout: float | None = None) -> dict[str, Any]:
    """One structured-output call. Returns the parsed JSON object."""
    if not config.GEMINI_API_KEY:
        raise GeminiError("GEMINI_API_KEY is not set")
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"responseMimeType": "application/json", "responseSchema": to_gemini_schema(schema),
                             "temperature": temperature},
    }
    if config.GEMINI_THINKING:
        body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": config.GEMINI_THINKING}
    r = await _post_with_fallback(body, timeout or config.GEMINI_TIMEOUT)
    data = r.json()
    if (fb := data.get("promptFeedback", {})).get("blockReason"):
        raise GeminiError(f"blocked: {fb['blockReason']}")
    cands = data.get("candidates") or []
    if not cands:
        raise GeminiError("no answer returned")
    finish = cands[0].get("finishReason")
    if finish not in (None, "STOP"):
        raise GeminiError(f"stopped: {finish}")
    text = "".join(p.get("text", "") for p in cands[0].get("content", {}).get("parts", []) if not p.get("thought"))
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise GeminiError(f"not JSON: {text[:200]}") from e


TRANSCRIBE_SYSTEM = """\
You transcribe short voice notes from livestock farmers in rural India. They may speak Hindi, Bhojpuri,
Marathi, Kannada, Tamil, Telugu, Bengali, Odia, English, or mix languages.
- transcript: exactly what was said, in the script that language is normally written in (Devanagari,
  Tamil, Kannada, ...). English is always written in English (Latin) letters, never transliterated.
  Do not translate and do not add anything. Empty if nothing intelligible was said.
- language_code: the main language spoken. Bhojpuri ("बा", "हमार", "रउआ") is "bho", not "hi".
- clear: false if it is mostly noise, silence, cut off, or you are unsure of the words.
"""

TRANSCRIBE_SCHEMA = {
    "type": "object",
    "properties": {
        "transcript": {"type": "string"},
        "language_code": {"type": "string", "enum": ["hi", "bho", "mr", "kn", "ta", "te", "bn", "or", "en", "other"]},
        "clear": {"type": "boolean"},
    },
    "required": ["transcript", "language_code", "clear"],
}


async def transcribe(audio_path: Path, lang_hint: str | None = None) -> dict[str, Any]:
    ask = "Transcribe this voice note."
    if lang_hint:
        ask += f" The speaker most likely uses language code '{lang_hint}', but trust what you hear."
    return await generate_json(TRANSCRIBE_SYSTEM, [audio_part(audio_path), {"text": ask}],
                               TRANSCRIBE_SCHEMA, temperature=0.0)
