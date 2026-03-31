from __future__ import annotations

from difflib import SequenceMatcher


class Reranker:
    def __init__(self, model_name: str = "", batch_size: int = 256) -> None:
        self.model_name = model_name
        self.batch_size = batch_size

    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[float]:
        scores: list[float] = []
        for left, right in pairs:
            score = SequenceMatcher(None, left or "", right or "").ratio()
            scores.append(float(score))
        return scores