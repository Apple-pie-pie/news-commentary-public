from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class NewsRecord:
    article_id: str
    title: str
    summary: str
    full_text: str
    source: str
    category: str
    cluster_id: str
    importance_score: float
    url: str
    publish_time: str
    dossier_path: str | None = None
    dossier: dict[str, Any] | None = None
    related_articles: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class NormalizedNews:
    record: NewsRecord
    analysis_input_text: str
    normalized_related: list[str]


@dataclass
class RouteResult:
    deep_analysis_items: list[NormalizedNews]
    brief_items: list[NormalizedNews]
    skipped_items: list[dict[str, str]]


@dataclass
class RunContext:
    run_id: str
    run_date: str
    output_dir: Path
