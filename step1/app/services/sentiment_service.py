from __future__ import annotations

from app.models.sentiment_runner import SentimentRunner


class SentimentService:
    def __init__(
        self,
        model_name: str = "IDEA-CCNL/Erlangshen-Roberta-110M-Sentiment",
        coefficient: float = 1.0,
    ) -> None:
        self.runner = SentimentRunner(model_name=model_name)
        self.coefficient = float(coefficient)

    def run(self, items: list[dict]) -> list[dict]:
        coeff = self.coefficient
        # Cluster-level sentiment: representative sentiment * cluster size.
        # For items without cluster_id, fallback to per-item sentiment.
        cluster_map: dict[str, list[dict]] = {}
        for item in items:
            cid = str(item.get("cluster_id", "") or "")
            if cid:
                cluster_map.setdefault(cid, []).append(item)

        handled_ids: set[int] = set()
        for cid, members in cluster_map.items():
            representative = next((x for x in members if x.get("is_representative")), members[0])
            probs = self.runner.predict(representative.get("digest_text", ""))
            p_neg = float(probs.get("p_neg", 0.0))
            p_neu = float(probs.get("p_neu", 0.0))
            p_pos = float(probs.get("p_pos", 0.0))
            sentiment_value = float(probs.get("sentiment_value", p_pos - p_neg))
            sentiment_value = max(-1.0, min(1.0, sentiment_value))
            cluster_size = len(members)
            cluster_sentiment_score = sentiment_value * coeff * cluster_size

            for m in members:
                m["p_neg"] = p_neg
                m["p_neu"] = p_neu
                m["p_pos"] = p_pos
                m["sentiment_value"] = sentiment_value
                m["representative_sentiment_value"] = sentiment_value
                m["cluster_size"] = cluster_size
                m["sentiment_score"] = cluster_sentiment_score
                handled_ids.add(id(m))

        for item in items:
            if id(item) in handled_ids:
                continue
            probs = self.runner.predict(item.get("digest_text", ""))
            p_neg = float(probs.get("p_neg", 0.0))
            p_neu = float(probs.get("p_neu", 0.0))
            p_pos = float(probs.get("p_pos", 0.0))
            sentiment_value = float(probs.get("sentiment_value", p_pos - p_neg))
            sentiment_value = max(-1.0, min(1.0, sentiment_value))
            score = sentiment_value * coeff
            item["p_neg"] = p_neg
            item["p_neu"] = p_neu
            item["p_pos"] = p_pos
            item["sentiment_value"] = sentiment_value
            item["representative_sentiment_value"] = sentiment_value
            item["cluster_size"] = 1
            item["sentiment_score"] = score
        return items
