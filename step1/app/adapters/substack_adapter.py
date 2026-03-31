from __future__ import annotations

from datetime import datetime

import feedparser
import json
from pathlib import Path

from app.adapters.web_common import extract_main_text, fetch_html, parse_datetime_maybe
from app.services.types import RawItem


class SubstackAdapter:
    source_name = "substack"

    def _try_playwright_extract(self, url: str) -> str:
        cookie_path = Path("data/cookies/substack_cookies.json")
        if not cookie_path.exists():
            return ""
        try:
            from playwright.sync_api import sync_playwright

            cookies = json.loads(cookie_path.read_text(encoding="utf-8"))
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context()
                if isinstance(cookies, list) and cookies:
                    context.add_cookies(cookies)
                page = context.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=20000)
                html = page.content()
                browser.close()
                return html
        except Exception:
            return ""

    def fetch(self, window_start: datetime, window_end: datetime, sources: dict) -> list[RawItem]:
        out: list[RawItem] = []
        publications = sources.get("substack", {}).get("publications", [])
        paid_links = sources.get("substack", {}).get("paid_links", [])
        for pub in publications:
            pub = str(pub).strip()
            if not pub:
                continue
            feed_url = pub if pub.startswith("http") else f"https://{pub}.substack.com/feed"
            parsed = feedparser.parse(feed_url)
            for entry in parsed.entries[:80]:
                link = (entry.get("link") or "").strip()
                title = (entry.get("title") or "").strip()
                summary = (entry.get("summary") or "").strip()
                published = parse_datetime_maybe(entry.get("published") or entry.get("updated"))
                if published and (published < window_start or published >= window_end):
                    continue

                body = summary
                raw_html = summary
                if link:
                    try:
                        html = fetch_html(link)
                        raw_html = html
                        extracted = extract_main_text(html)
                        if extracted:
                            body = extracted
                    except Exception:
                        pass

                out.append(
                    RawItem(
                        source_name=self.source_name,
                        source_doc_id=link or title,
                        source_url=link,
                        title_original=title,
                        body_original=body,
                        summary_original=summary[:180],
                        publish_time=published,
                        language_code="en",
                        raw_html=raw_html,
                    )
                )

        for link in paid_links:
            link = str(link).strip()
            if not link:
                continue
            html = self._try_playwright_extract(link)
            if not html:
                continue
            body = extract_main_text(html) or ""
            out.append(
                RawItem(
                    source_name=self.source_name,
                    source_doc_id=link,
                    source_url=link,
                    title_original="Substack Paid Article",
                    body_original=body,
                    summary_original=body[:180],
                    publish_time=None,
                    language_code="en",
                    raw_html=html,
                )
            )
        return out
