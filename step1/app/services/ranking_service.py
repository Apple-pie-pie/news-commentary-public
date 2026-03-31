from __future__ import annotations


def _normalize(values: list[float]) -> list[float]:
    if not values:
        return []
    low = min(values)
    high = max(values)
    if high == low:
        return [1.0 for _ in values]
    return [(v - low) / (high - low) for v in values]


class RankingService:
    def run(self, items: list[dict]) -> list[dict]:
        cn_intl = [x for x in items if x.get("bucket_type") in {"CN_WEB", "INTL_WEB"}]
        mail_subs = [x for x in items if x.get("bucket_type") == "MAIL_SUBS"]
        others = [x for x in items if x.get("bucket_type") not in {"CN_WEB", "INTL_WEB", "MAIL_SUBS"}]

        size_norm = _normalize([1.0 for _ in cn_intl])
        imp_norm = _normalize([float(x.get("importance_score", 50.0)) for x in cn_intl])
        for idx, item in enumerate(cn_intl):
            item["rank_score"] = 0.6 * size_norm[idx] + 0.4 * imp_norm[idx]

        cn_intl.sort(key=lambda x: float(x.get("rank_score", 0.0)), reverse=True)
        mail_subs.sort(key=lambda x: x.get("publish_time") or x.get("fetch_time"), reverse=True)
        others.sort(key=lambda x: x.get("publish_time") or x.get("fetch_time"), reverse=True)
        ranked = cn_intl + mail_subs + others

        for i, item in enumerate(ranked, start=1):
            item["display_order"] = i
        return ranked
