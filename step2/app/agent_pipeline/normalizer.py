from __future__ import annotations

import re
from datetime import datetime

from app.agent_pipeline.schemas import NewsRecord, NormalizedNews


def _clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text


def _normalize_related(related: list[dict]) -> list[str]:
    items: list[str] = []
    for idx, row in enumerate(related, start=1):
        title = str(row.get("title", "")).strip()
        summary = str(row.get("summary", "")).strip()
        url = str(row.get("url", "")).strip()
        if title or summary:
            items.append(f"{idx}. {title} | {summary} | {url}")
    return items


def _normalize_time(raw: str) -> str:
    value = (raw or "").strip()
    if not value:
        return ""
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).isoformat()
    except Exception:
        return value


def normalize_record(record: NewsRecord) -> NormalizedNews:
    clean_title = _clean_text(record.title)
    clean_summary = _clean_text(record.summary)
    clean_body = _clean_text(record.full_text)
    normalized_related = _normalize_related(record.related_articles)
    publish_time = _normalize_time(record.publish_time)

    related_text = "\n".join(normalized_related) if normalized_related else "None"
    analysis_input_text = (
        f"[Title]\n{clean_title}\n\n"
        f"[Summary]\n{clean_summary}\n\n"
        f"[Body]\n{clean_body}\n\n"
        f"[Source]\n{record.source}\n\n"
        f"[Category]\n{record.category}\n\n"
        f"[Publish Time]\n{publish_time}\n\n"
        f"[Related]\n{related_text}\n"
    )

    return NormalizedNews(
        record=record,
        analysis_input_text=analysis_input_text,
        normalized_related=normalized_related,
    )


def normalize_records(records: list[NewsRecord]) -> list[NormalizedNews]:
    return [normalize_record(record) for record in records]
