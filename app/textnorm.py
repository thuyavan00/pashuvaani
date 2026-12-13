"""One spelling for each word, so word lists match what speech-to-text actually writes.

The same Hindi word arrives with or without the nukta dot (ड़/ड), with ँ or ं, composed or decomposed.
Both the text and the patterns go through `norm`, so every list needs only one spelling."""

from __future__ import annotations

import re
import unicodedata

_DROP = dict.fromkeys(map(ord, "़়਼଼​‌‍﻿"))   # nuktas, zero-width marks
_SAME = str.maketrans({"ँ": "ं", "ॉ": "ो", "’": "'", "‘": "'"})


def spelling(text: str) -> str:
    """Normalise spelling but keep upper/lower case (safe for regular expressions)."""
    return unicodedata.normalize("NFD", text or "").translate(_DROP).translate(_SAME)


def norm(text: str) -> str:
    return spelling(text).lower()


def compile_any(patterns: list[str]) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{spelling(p)})" for p in patterns), re.IGNORECASE)
