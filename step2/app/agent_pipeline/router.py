from __future__ import annotations

from app.agent_pipeline.schemas import NormalizedNews, RouteResult


def route_news(
    items: list[NormalizedNews],
    top_k: int,
    extra_k: int,
    max_items: int,
    min_text_length: int,
) -> RouteResult:
    # top_k/extra_k/max_items/min_text_length are kept for signature compatibility,
    # but routing now analyzes all categories and all items.
    _ = (top_k, extra_k, max_items, min_text_length)

    skipped_items: list[dict[str, str]] = []

    deep_items: list[NormalizedNews] = []
    for item in items:
        if not (item.record.full_text or "").strip():
            skipped_items.append({"article_id": item.record.article_id, "reason": "empty_text"})
            continue
        deep_items.append(item)

    deep_items = sorted(deep_items, key=lambda x: x.record.importance_score, reverse=True)
    brief_items: list[NormalizedNews] = []

    return RouteResult(
        deep_analysis_items=deep_items,
        brief_items=brief_items,
        skipped_items=skipped_items,
    )
