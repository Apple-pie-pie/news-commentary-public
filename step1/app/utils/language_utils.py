from __future__ import annotations

from langdetect import detect


def detect_language(text: str) -> str:
    if not text.strip():
        return "unknown"
    try:
        return detect(text)
    except Exception:
        return "unknown"
