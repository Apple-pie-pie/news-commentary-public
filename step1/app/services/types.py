from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class RawItem:
    source_name: str
    source_doc_id: str
    source_url: str
    title_original: str
    body_original: str
    summary_original: str = ""
    publish_time: datetime | None = None
    fetch_time: datetime = field(default_factory=datetime.utcnow)
    language_code: str = "unknown"
    raw_html: str = ""
    author: str = ""
    raw_object_key: str = ""


@dataclass
class PipelineWindow:
    run_id: str
    window_start: datetime
    window_end: datetime
