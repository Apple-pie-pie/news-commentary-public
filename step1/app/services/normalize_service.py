from __future__ import annotations

from app.services.types import RawItem
from app.utils.hash_utils import sha256_text
from app.utils.language_utils import detect_language
from app.utils.text_cleaner import clean_text


class NormalizeService:
    def run(self, items: list[RawItem]) -> list[dict]:
        normalized: list[dict] = []
        for item in items:
            title = clean_text(item.title_original)
            body = clean_text(item.body_original)
            lang = item.language_code if item.language_code != "unknown" else detect_language(title + "\n" + body)
            analysis_text_zh = clean_text(f"{title}\n{item.summary_original}\n{body[:1200]}")
            normalized.append(
                {
                    "source_name": item.source_name,
                    "source_doc_id": item.source_doc_id,
                    "source_url": item.source_url,
                    "title_original": title,
                    "language_code": lang,
                    "publish_time": item.publish_time,
                    "fetch_time": item.fetch_time,
                    "analysis_text_zh": analysis_text_zh,
                    "normalized_text_hash": sha256_text(analysis_text_zh),
                    "body_original": body,
                    "raw_html": item.raw_html,
                    "raw_object_key": item.raw_object_key,
                }
            )
        return normalized
