"""ffmpeg helpers: noise reduction before speech-to-text, and voice-reply encoding (OGG/Opus)."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from pathlib import Path

log = logging.getLogger(__name__)

# Farm noise is mostly low rumble (generators, wind, animals) plus broadband hiss.
# highpass cuts rumble, afftdn removes stationary noise, speechnorm evens out quiet/far speakers.
DENOISE_FILTER = "highpass=f=120,lowpass=f=7000,afftdn=nf=-25,speechnorm=e=6:r=0.0001:l=1"


async def _run(*args: str) -> bytes:
    proc = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    out, err = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"{args[0]} failed: {err.decode(errors='ignore')[-400:]}")
    return out


async def duration_seconds(path: Path) -> float:
    """0.0 when unknown: browser recordings often have no duration header, or ffprobe is missing."""
    try:
        out = await _run("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path))
        return float(json.loads(out)["format"]["duration"])
    except (RuntimeError, OSError, KeyError, ValueError, TypeError):
        return 0.0


SILENCE_DB = -50.0   # quiet, far-away speech still peaks well above this


async def is_silent(path: Path) -> bool:
    """True when nothing was recorded. Speech-to-text can "hear" a word in pure silence (it once returned "yes"),
    so silent recordings never reach it. Unknown (ffmpeg missing, odd file) counts as not silent."""
    try:
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "volumedetect", "-f", "null", "-",
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
        _, err = await proc.communicate()
    except OSError:
        return False
    m = re.search(r"max_volume: (-?[\d.]+|-inf) dB", err.decode(errors="ignore"))
    return bool(m) and (m.group(1) == "-inf" or float(m.group(1)) < SILENCE_DB)


async def denoise_to_wav(src: Path) -> Path:
    """Decode any input (browsers record WebM/Opus or MP4) into denoised 16 kHz mono WAV for STT."""
    dst = src.with_suffix(".clean.wav")
    await _run("ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-af", DENOISE_FILTER,
               "-ac", "1", "-ar", "16000", str(dst))
    return dst


async def to_whatsapp_voice(src: Path) -> Path:
    """Voice replies are OGG/Opus mono: small files that play in the app."""
    dst = src.with_suffix(".ogg")
    await _run("ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-c:a", "libopus", "-b:a", "24k",
               "-ac", "1", "-ar", "16000", "-application", "voip", str(dst))
    return dst


async def concat_wavs(parts: list[Path], dst: Path) -> Path:
    if len(parts) == 1:
        return parts[0]
    lst = dst.with_suffix(".txt")
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in parts))
    await _run("ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), str(dst))
    return dst
