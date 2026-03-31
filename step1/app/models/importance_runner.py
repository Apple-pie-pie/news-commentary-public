from __future__ import annotations


class ImportanceRunner:
    def __init__(self, model_name: str = "") -> None:
        self.model_name = model_name

    def score_importance(self, text: str) -> dict:
        size = len((text or "").strip())
        score = max(35, min(95, 35 + size // 40))
        if score >= 80:
            level = "high"
        elif score >= 60:
            level = "medium"
        else:
            level = "low"
        return {
            "importance_score": int(score),
            "importance_level": level,
            "reason": "fallback scorer by text length",
        }