from __future__ import annotations


class SentimentRunner:
    def __init__(self, model_name: str = "") -> None:
        self.model_name = model_name

    def predict(self, text: str) -> dict:
        value = (text or "").lower()
        negative_words = ["fall", "risk", "decline", "drop", "bear", "loss", "down"]
        positive_words = ["rise", "growth", "gain", "bull", "up", "strong", "improve"]

        neg_hits = sum(1 for word in negative_words if word in value)
        pos_hits = sum(1 for word in positive_words if word in value)
        sentiment_value = 0.0
        if pos_hits or neg_hits:
            sentiment_value = (pos_hits - neg_hits) / max(pos_hits + neg_hits, 1)

        p_neg = max(0.0, min(1.0, 0.33 + (-sentiment_value * 0.34)))
        p_pos = max(0.0, min(1.0, 0.33 + (sentiment_value * 0.34)))
        p_neu = max(0.0, 1.0 - p_neg - p_pos)
        return {
            "p_neg": p_neg,
            "p_neu": p_neu,
            "p_pos": p_pos,
            "sentiment_value": sentiment_value,
        }