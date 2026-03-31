from __future__ import annotations

from app.utils.sentence_splitter import split_sentences


class QwenRunner:
    def __init__(self, model_path: str = "") -> None:
        self.model_path = model_path

    def summarize_zh(self, text: str) -> str:
        sentences = split_sentences(text or "")
        if not sentences:
            return ""
        return " ".join(sentences[:3])[:360]