from __future__ import annotations

from datetime import datetime, timedelta
import feedparser
import os
import requests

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


class GuardianWebAdapter:
    source_name = "guardian"

    @staticmethod
    def _is_in_window(published: datetime | None, window_start: datetime, window_end: datetime) -> bool:
        if published is None:
            return True
        try:
            return window_start <= published < window_end
        except TypeError:
            # Normalize tz-aware timestamps for safe comparison with naive window values.
            fixed = published.replace(tzinfo=None)
            return window_start <= fixed < window_end

    def _fetch_from_rss(self, feed_url: str, window_start: datetime, window_end: datetime) -> list[RawItem]:
        out: list[RawItem] = []
        parsed = feedparser.parse(feed_url)
        for entry in parsed.entries[:120]:
            link = (entry.get("link") or "").strip()
            if not link or "theguardian.com" not in link or not is_article_url(link):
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
                    language_code="en",
                    raw_html=html,
                )
            )
            if len(out) >= 80:
                return out
        return out

    def _fetch_from_api(
        self,
        api_key: str,
        section: str,
        window_start: datetime,
        window_end: datetime,
    ) -> list[RawItem]:
        out: list[RawItem] = []
        params = {
            "api-key": api_key,
            "section": section,
            "from-date": window_start.date().isoformat(),
            "to-date": (window_end - timedelta(seconds=1)).date().isoformat(),
            "order-by": "newest",
            "page-size": 50,
            "show-fields": "headline,trailText,bodyText",
        }
        try:
            resp = requests.get("https://content.guardianapis.com/search", params=params, timeout=20)
            resp.raise_for_status()
            payload = resp.json()
        except Exception:
            return out

        results = payload.get("response", {}).get("results", [])
        for item in results:
            url = (item.get("webUrl") or "").strip()
            if not url or "theguardian.com" not in url or not is_article_url(url):
                continue

            fields = item.get("fields") or {}
            title = (fields.get("headline") or item.get("webTitle") or "").strip()
            body = (fields.get("bodyText") or fields.get("trailText") or "").strip()
            if not is_good_article_content(title, body):
                continue

            published = parse_datetime_maybe(item.get("webPublicationDate"))
            if not self._is_in_window(published, window_start, window_end):
                continue

            out.append(
                RawItem(
                    source_name=self.source_name,
                    source_doc_id=url,
                    source_url=url,
                    title_original=title,
                    body_original=body,
                    summary_original=body[:180],
                    publish_time=published,
                    language_code="en",
                    raw_html="",
                )
            )
            if len(out) >= 80:
                return out
        return out

    def fetch(self, window_start: datetime, window_end: datetime, sources: dict) -> list[RawItem]:
        out: list[RawItem] = []
        guardian_cfg = sources.get("guardian", {})
        seeds = guardian_cfg.get("seeds", [])
        section = (guardian_cfg.get("section") or "world").strip() or "world"

        # Prefer official API when key is configured; fallback to RSS/web if API returns no rows.
        api_key = (os.getenv("GUARDIAN_API_KEY") or guardian_cfg.get("api_key") or "").strip()
        if api_key:
            rows = self._fetch_from_api(api_key=api_key, section=section, window_start=window_start, window_end=window_end)
            out.extend(rows)
            if len(out) >= 80:
                return out

        fallback_feeds = [
            "https://www.theguardian.com/international/rss",
            "https://www.theguardian.com/uk-news/rss",
            "https://www.theguardian.com/world/rss",
        ]
        tried_feeds: list[str] = []
        for seed in seeds:
            if "/rss" in seed or seed.endswith(".xml"):
                tried_feeds.append(seed)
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
                if "theguardian.com" not in url or not is_article_url(url):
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
                if publish_time and (publish_time < window_start or publish_time >= window_end):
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
                        language_code="en",
                        raw_html=html,
                    )
                )

                if len(out) >= 80:
                    return out

        if not out:
            for feed in fallback_feeds:
                if feed in tried_feeds:
                    continue
                try:
                    rows = self._fetch_from_rss(feed, window_start, window_end)
                    out.extend(rows)
                except Exception:
                    pass
                if len(out) >= 80:
                    return out
        return out
