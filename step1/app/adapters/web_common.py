from __future__ import annotations

from datetime import datetime
from urllib.parse import urljoin, urlparse

import requests
import trafilatura
from bs4 import BeautifulSoup
from dateutil import parser as dt_parser


def fetch_html(url: str, timeout: int = 15) -> str:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    resp = requests.get(url, headers=headers, timeout=timeout)
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or resp.encoding
    return resp.text


def extract_links(seed_url: str, html: str) -> list[str]:
    soup = BeautifulSoup(html, "lxml")
    links: list[str] = []
    for a in soup.select("a[href]"):
        href = (a.get("href") or "").strip()
        if not href:
            continue
        full = urljoin(seed_url, href)
        if not full.startswith("http"):
            continue
        links.append(full)
    # Keep order and unique.
    seen = set()
    out = []
    for x in links:
        if x in seen:
            continue
        seen.add(x)
        out.append(x)
    return out


def is_article_url(url: str) -> bool:
    p = urlparse(url)
    path = p.path.lower()
    if len(path) < 8 or path in {"/", "/index", "/index.html", "/index.shtml"}:
        return False
    bad_tokens = ["/video", "/live", "/photo", "/special", "/topic", "/search", "/index"]
    if any(t in path for t in bad_tokens):
        return False
    tokens = ["article", "news", "world", "content", "202", ".shtml", ".html"]
    return any(t in path for t in tokens)


def is_good_article_content(title: str, body: str) -> bool:
    t = (title or "").strip()
    b = (body or "").strip()
    if len(t) < 8:
        return False
    # Filter out homepage/section snippets and noisy extraction outputs.
    if len(b) < 220:
        return False
    return True


def extract_main_text(html: str) -> str:
    text = trafilatura.extract(html, include_comments=False, include_tables=False)
    return (text or "").strip()


def extract_title(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    og = soup.select_one("meta[property='og:title']")
    if og and og.get("content"):
        return og.get("content").strip()
    if soup.title and soup.title.text:
        return soup.title.text.strip()
    h1 = soup.select_one("h1")
    return h1.text.strip() if h1 and h1.text else ""


def parse_datetime_maybe(value: str | None) -> datetime | None:
    if not value:
        return None
    value = value.strip()
    if not value:
        return None
    try:
        return dt_parser.parse(value)
    except Exception:
        return None


def extract_publish_time(html: str) -> datetime | None:
    soup = BeautifulSoup(html, "lxml")
    candidates = [
        soup.select_one("meta[property='article:published_time']"),
        soup.select_one("meta[name='pubdate']"),
        soup.select_one("meta[name='publishdate']"),
        soup.select_one("time[datetime]"),
    ]
    for c in candidates:
        if c is None:
            continue
        value = c.get("content") or c.get("datetime")
        dt = parse_datetime_maybe(value)
        if dt is not None:
            return dt
    return None
