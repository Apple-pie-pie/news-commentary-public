from __future__ import annotations

import re


SPACE_RE = re.compile(r"\s+")


def clean_text(text: str) -> str:
    text = text.replace("\u3000", " ")
    text = SPACE_RE.sub(" ", text)
    return text.strip()
