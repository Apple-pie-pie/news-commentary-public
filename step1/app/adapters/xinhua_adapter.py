from __future__ import annotations

from datetime import datetime
import feedparser

from app.adapters.web_common import (
    extract_links,
    extract_main_text,
    extract_publish_time,
    extract_title,
    fetch_html,
    is_good_article_content,
    is_article_url,
    parse_datetime_maybe,
)
from app.services.types import RawItem


class XinhuaAdapter:
    source_name = "xinhua"

    @staticmethod
    def _is_in_window(published: datetime | None, window_start: datetime, window_end: datetime) -> bool:
        if published is None:
            return True
        try:
            return window_start <= published < window_end
        except TypeError:
            fixed = published.replace(tzinfo=None)
            return window_start <= fixed < window_end

    def _fetch_from_rss(self, feed_url: str, window_start: datetime, window_end: datetime) -> list[RawItem]:
        out: list[RawItem] = []
        parsed = feedparser.parse(feed_url)
        for entry in parsed.entries[:120]:
            link = (entry.get("link") or "").strip()
            if not link or "news.cn" not in link or not is_article_url(link):
                continue
            published = parse_datetime_maybe(entry.get("published") or entry.get("updated"))
            if not self._is_in_window(published, window_start, window_end):
                continue
            try:
                html = fetch_html(link)
            except Exception:
                continue
            title = extract_title(html) or (entry.get("title") or "").strip()
            body = extract_main_text(html)
            if not is_good_article_content(title, body):
                continue
            out.append(
                RawItem(
                    source_name=self.source_name,
                    source_doc_id=link,
                    source_url=link,
                    title_original=title,
                    body_original=body,
                    summary_original=body[:180],
                    publish_time=published,
                    language_code="zh-cn",
                    raw_html=html,
                )
            )
            if len(out) >= 80:
                return out
        return out

    def fetch(self, window_start: datetime, window_end: datetime, sources: dict) -> list[RawItem]:
        out: list[RawItem] = []
        seeds = sources.get("xinhua", {}).get("seeds", [])
        for seed in seeds:
            if "/rss" in seed or seed.endswith(".xml"):
                try:
                    rows = self._fetch_from_rss(seed, window_start, window_end)
                    out.extend(rows)
                except Exception:
                    pass
                if len(out) >= 80:
                    return out
                continue

            try:
                seed_html = fetch_html(seed)
            except Exception:
                continue

            for url in extract_links(seed, seed_html):
                if "news.cn" not in url or not is_article_url(url):
                    continue
                try:
                    html = fetch_html(url)
                except Exception:
                    continue

                title = extract_title(html)
                body = extract_main_text(html)
                if not is_good_article_content(title, body):
                    continue

                publish_time = extract_publish_time(html)
                if not self._is_in_window(publish_time, window_start, window_end):
                    continue

                out.append(
                    RawItem(
                        source_name=self.source_name,
                        source_doc_id=url,
                        source_url=url,
                        title_original=title,
                        body_original=body,
                        summary_original=body[:180],
                        publish_time=publish_time,
                        language_code="zh-cn",
                        raw_html=html,
                    )
                )

                if len(out) >= 80:
                    return out
        return out
