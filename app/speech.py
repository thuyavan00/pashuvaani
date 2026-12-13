"""Speech-to-text and text-to-speech.

With a Sarvam key, Sarvam does all the audio: speech-to-text (saaras, language auto-detected) and the
spoken replies (bulbul). Gemini is then used only for thinking (triage). Without Sarvam, Gemini listens.
STT order: Sarvam -> Gemini (only when there is no Sarvam key) -> Bhashini ASR -> Whisper.
If TTS fails, the farmer still gets the text, and the app reads it with the browser's voice.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import math
import uuid
from dataclasses import dataclass
from pathlib import Path

import httpx

from . import audio, config, languages

log = logging.getLogger(__name__)

SARVAM_BASE = "https://api.sarvam.ai"
SARVAM_MAX_SECONDS = 28  # Sarvam's REST STT takes up to 30 s per request; longer notes are chunked
TTS_MAX_CHARS = 1500     # Bulbul accepts up to 2,500 characters per request


@dataclass
class Transcription:
    text: str
    language: str          # our language key (hi, kn, ...)
    confidence: float      # 0..1 (heuristic when the provider gives none)
    provider: str
    duration: float


class STTError(Exception):
    pass


def _heuristic_confidence(text: str, duration: float, lang_prob: float | None) -> float:
    """Sarvam returns no word confidences, so estimate one.

    Signals: empty/near-empty transcript for a long clip (noise or silence), implausibly few words
    per second, and the language-ID probability when the API returns it.
    """
    words = len(text.split())
    if words == 0:
        return 0.0
    wps = words / max(duration, 0.5)
    rate_score = 1.0 if wps >= 0.8 else max(0.0, wps / 0.8)
    score = 0.4 + 0.6 * rate_score
    if lang_prob is not None:
        score = min(score, 0.3 + 0.7 * float(lang_prob))
    return round(score, 2)


async def _split(wav: Path, seconds: int) -> list[Path]:
    pattern = wav.with_name(wav.stem + ".part%03d.wav")
    await audio._run("ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-f", "segment",
                     "-segment_time", str(seconds), "-c", "copy", str(pattern))
    return sorted(wav.parent.glob(wav.stem + ".part*.wav"))


_sarvam_good = 0


async def sarvam_post(client: httpx.AsyncClient, url: str, **kwargs) -> httpx.Response:
    """POST to Sarvam with the first key that works: 401/402/403/429 (refused, credits used up, limit)
    move on to the backup keys (SARVAM_API_KEY_2, _3)."""
    global _sarvam_good
    keys = config.sarvam_keys()
    files = kwargs.pop("files", None)
    r = None
    for i in range(len(keys)):
        idx = (_sarvam_good + i) % len(keys)
        if files:   # a file is read once per request: rewind it for the next key
            for v in files.values():
                v[1].seek(0)
        r = await client.post(url, headers={"api-subscription-key": keys[idx]}, files=files, **kwargs)
        if r.status_code not in (401, 402, 403, 429) or i == len(keys) - 1:
            if r.status_code < 400:
                _sarvam_good = idx
            return r
        log.warning("Sarvam key %d of %d answered %s; trying the next key", idx + 1, len(keys), r.status_code)
    return r  # type: ignore[return-value]


async def _sarvam_stt(wav: Path, duration: float, client: httpx.AsyncClient) -> Transcription:
    parts = [wav] if duration <= SARVAM_MAX_SECONDS else await _split(wav, SARVAM_MAX_SECONDS - 2)
    texts, langs, probs = [], [], []
    for p in parts:
        with p.open("rb") as fh:
            r = await sarvam_post(
                client, f"{SARVAM_BASE}/speech-to-text",
                data={"model": config.SARVAM_STT_MODEL, "language_code": "unknown", "mode": "transcribe"},
                files={"file": (p.name, fh, "audio/wav")},
                timeout=60,
            )
        if r.status_code >= 400:
            raise STTError(f"sarvam {r.status_code}: {r.text[:200]}")
        body = r.json()
        texts.append(body.get("transcript", "").strip())
        if body.get("language_code"):
            langs.append(body["language_code"])
        if body.get("language_probability") is not None:
            probs.append(float(body["language_probability"]))
    text = " ".join(t for t in texts if t)
    lang = languages.normalize(max(set(langs), key=langs.count) if langs else None)
    prob = sum(probs) / len(probs) if probs else None
    return Transcription(text, lang, _heuristic_confidence(text, duration, prob), "sarvam", duration)


async def _gemini_stt(wav: Path, duration: float, lang_hint: str | None = None) -> Transcription:
    """Gemini listens to the recording: transcript in the speaker's script plus the detected language."""
    from . import gemini
    try:
        out = await gemini.transcribe(wav, lang_hint)
    except gemini.GeminiError as e:
        raise STTError(f"gemini: {e}") from e
    text = (out.get("transcript") or "").strip()
    lang = languages.normalize(None if out.get("language_code") == "other" else out.get("language_code"))
    conf = _heuristic_confidence(text, duration, None) if out.get("clear", True) else min(0.3, _heuristic_confidence(text, duration, None))
    return Transcription(text, lang, conf, "gemini", duration)


async def _bhashini_stt(wav: Path, duration: float, lang_hint: str, client: httpx.AsyncClient) -> Transcription:
    lang = languages.normalize(lang_hint)
    src = {"bho": "hi", "or": "or"}.get(lang, lang)
    payload = {
        "pipelineTasks": [{
            "taskType": "asr",
            "config": {"language": {"sourceLanguage": src}, "serviceId": config.BHASHINI_ASR_SERVICE_ID,
                       "audioFormat": "wav", "samplingRate": 16000},
        }],
        "inputData": {"audio": [{"audioContent": base64.b64encode(wav.read_bytes()).decode()}]},
    }
    r = await client.post(config.BHASHINI_URL, json=payload, headers={"Authorization": config.BHASHINI_KEY},
                          timeout=60)
    if r.status_code >= 400:
        raise STTError(f"bhashini {r.status_code}: {r.text[:200]}")
    text = r.json()["pipelineResponse"][0]["output"][0]["source"].strip()
    return Transcription(text, lang, _heuristic_confidence(text, duration, None), "bhashini", duration)


async def _whisper_stt(wav: Path, duration: float, client: httpx.AsyncClient) -> Transcription:
    headers = {"Authorization": f"Bearer {config.WHISPER_API_KEY}"} if config.WHISPER_API_KEY else {}
    with wav.open("rb") as fh:
        r = await client.post(
            config.WHISPER_URL, headers=headers,
            data={"model": "whisper-1", "response_format": "verbose_json"},
            files={"file": (wav.name, fh, "audio/wav")}, timeout=120,
        )
    if r.status_code >= 400:
        raise STTError(f"whisper {r.status_code}: {r.text[:200]}")
    body = r.json()
    text = body.get("text", "").strip()
    segs = body.get("segments") or []
    if segs:
        conf = math.exp(sum(s.get("avg_logprob", -1.0) for s in segs) / len(segs))
        conf = min(conf, 1 - sum(s.get("no_speech_prob", 0.0) for s in segs) / len(segs))
    else:
        conf = _heuristic_confidence(text, duration, None)
    return Transcription(text, languages.normalize(body.get("language")), round(conf, 2), "whisper", duration)


async def transcribe(src: Path, lang_hint: str | None = None, min_seconds: float | None = None) -> Transcription:
    """Denoise, then transcribe with the first provider that works."""
    duration = await audio.duration_seconds(src)
    if duration and duration < (config.MIN_AUDIO_SECONDS if min_seconds is None else min_seconds):
        return Transcription("", languages.normalize(lang_hint), 0.0, "too_short", duration)
    if await audio.is_silent(src):
        return Transcription("", languages.normalize(lang_hint), 0.0, "silent", duration)
    try:
        wav = await audio.denoise_to_wav(src)
    except RuntimeError as e:
        log.warning("denoise failed, using raw audio: %s", e)
        wav = src
    errors = []
    async with httpx.AsyncClient() as client:
        available = {
            "gemini": (lambda: _gemini_stt(wav, duration, lang_hint)) if config.GEMINI_API_KEY else None,
            "sarvam": (lambda: _sarvam_stt(wav, duration, client)) if config.SARVAM_API_KEY else None,
            "bhashini": (lambda: _bhashini_stt(wav, duration, lang_hint or "hi", client))
            if config.BHASHINI_URL and config.BHASHINI_KEY else None,
            "whisper": (lambda: _whisper_stt(wav, duration, client)) if config.WHISPER_URL else None,
        }
        providers = [available[name] for name in config.STT_ORDER if available.get(name)]
        for p in providers:
            try:
                return await p()
            except (STTError, httpx.HTTPError, KeyError, IndexError, ValueError) as e:
                log.warning("STT provider failed: %s", e)
                errors.append(str(e))
    raise STTError("; ".join(errors) or "no STT provider configured (set GEMINI_API_KEY or SARVAM_API_KEY)")


def _chunks(text: str, limit: int) -> list[str]:
    """Split on sentence ends (including the Devanagari danda) so voices don't cut mid-word."""
    import re
    sentences = re.split(r"(?<=[.!?।॥])\s+", text.strip())
    out, cur = [], ""
    for s in sentences:
        if len(cur) + len(s) + 1 > limit and cur:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append(cur)
    return out


async def synthesize(text: str, lang: str) -> Path | None:
    """Return an OGG/Opus voice note, or None if TTS is unavailable."""
    if not config.SARVAM_API_KEY or not text.strip():
        return None
    out_dir = config.MEDIA_DIR / "tts"
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = uuid.uuid4().hex
    parts: list[Path] = []
    try:
        async with httpx.AsyncClient() as client:
            for i, chunk in enumerate(_chunks(text, TTS_MAX_CHARS)):
                body = {"text": chunk, "language_code": languages.tts_code(lang),
                        "speaker": config.SARVAM_TTS_SPEAKER, "model": config.SARVAM_TTS_MODEL,
                        "pace": 0.95, "speech_sample_rate": 22050}
                r = await sarvam_post(client, f"{SARVAM_BASE}/text-to-speech", json=body, timeout=60)
                if r.status_code in (400, 422) and "target_language_code" in r.text:
                    # older API versions name the field target_language_code
                    body["target_language_code"] = body.pop("language_code")
                    r = await sarvam_post(client, f"{SARVAM_BASE}/text-to-speech", json=body, timeout=60)
                if r.status_code == 402:
                    log.error("Sarvam credits are used up; replies fall back to the browser voice")
                if r.status_code >= 400:
                    log.warning("Sarvam TTS %s: %s", r.status_code, r.text[:300])
                r.raise_for_status()
                wav = out_dir / f"{stem}.{i}.wav"
                wav.write_bytes(base64.b64decode("".join(r.json()["audios"])))
                parts.append(wav)
        joined = await audio.concat_wavs(parts, out_dir / f"{stem}.wav")
        return await audio.to_whatsapp_voice(joined)
    except (httpx.HTTPError, KeyError, ValueError, RuntimeError) as e:
        log.warning("TTS failed: %s", e)
        return None


async def synthesize_many(items: list[tuple[str, str]]) -> list[Path | None]:
    return await asyncio.gather(*(synthesize(t, l) for t, l in items))
