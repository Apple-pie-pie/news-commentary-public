from __future__ import annotations

import re


SENTENCE_SPLIT_RE = re.compile(r"(?<=[。！？!?\.])\s+")


def split_sentences(text: str) -> list[str]:
    text = text.strip()
    if not text:
        return []
    parts = SENTENCE_SPLIT_RE.split(text)
    return [p.strip() for p in parts if p.strip()]
