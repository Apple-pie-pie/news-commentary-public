from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any
from datetime import datetime

from app.agent_pipeline.schemas import NewsRecord
from app.common.exceptions import ValidationError


def _read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _extract_last_json_block(markdown_text: str) -> dict[str, Any]:
    # Parse the last fenced json block in markdown.
    matches = re.findall(r"```json\s*(\{[\s\S]*?\})\s*```", markdown_text, flags=re.IGNORECASE)
    if not matches:
        raise ValidationError("markdown input missing trailing json code block")
    return json.loads(matches[-1])


def _extract_header_value(markdown_text: str, key: str) -> str:
    pattern = re.compile(rf"^-\s*{re.escape(key)}:\s*(.+)$", flags=re.MULTILINE)
    m = pattern.search(markdown_text)
    return m.group(1).strip() if m else ""


def _parse_markdown_articles(markdown_text: str) -> list[dict[str, Any]]:
    header_re = re.compile(r"^##\s+(\d+)\.\s*(.+)$", flags=re.MULTILINE)
    headers = list(header_re.finditer(markdown_text))
    if not headers:
        return []

    generated_at = _extract_header_value(markdown_text, "generated_at")
    publish_time = generated_at or datetime.utcnow().isoformat()

    rows: list[dict[str, Any]] = []
    for idx, h in enumerate(headers):
        start = h.start()
        end = headers[idx + 1].start() if idx + 1 < len(headers) else len(markdown_text)
        block = markdown_text[start:end]

        title = h.group(2).strip()

        def pick(field: str) -> str:
            m = re.search(rf"^-\s*{re.escape(field)}:\s*(.+)$", block, flags=re.MULTILINE)
            return m.group(1).strip() if m else ""

        cluster_id = pick("cluster_id")
        source = pick("source")
        detail_url = pick("detail_url")
        summary = pick("summary")
        hotness = pick("hotness")

        body_m = re.search(r"^###\s*full_text\s*$([\s\S]*?)(?:\n---\n|\Z)", block, flags=re.MULTILINE)
        full_text = body_m.group(1).strip() if body_m else ""

        article_id_match = re.search(r"(\d+)$", detail_url)
        article_id = article_id_match.group(1) if article_id_match else str(h.group(1))

        try:
            importance_score = float(hotness) if hotness else 0.0
        except Exception:
            importance_score = 0.0

        category = cluster_id.split("-", 1)[0] if cluster_id else "ALL"
        rows.append(
            {
                "article_id": article_id,
                "title": title,
                "summary": summary,
                "full_text": full_text or summary,
                "source": source or "unknown",
                "category": category,
                "cluster_id": cluster_id or "",
                "importance_score": importance_score,
                "url": detail_url,
                "publish_time": publish_time,
                "dossier_path": "",
                "related_articles": [],
            }
        )

    return rows


def _load_from_markdown(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8")
    parsed_rows = _parse_markdown_articles(raw)

    data: dict[str, Any] = {}
    try:
        data = _extract_last_json_block(raw)
    except Exception:
        data = {}

    json_rows = data.get("agent_feed", []) if isinstance(data.get("agent_feed", []), list) else []
    if len(parsed_rows) >= len(json_rows) and parsed_rows:
        date_str = _extract_header_value(raw, "generated_at")[:10] if _extract_header_value(raw, "generated_at") else ""
        data["date"] = data.get("date") or date_str or datetime.utcnow().strftime("%Y-%m-%d")
        data["generated_at"] = data.get("generated_at") or _extract_header_value(raw, "generated_at")
        data["agent_feed"] = parsed_rows

    return data


def _pick_latest_daily_json(reports_dir: Path) -> Path | None:
    candidates = list(reports_dir.glob("*/*/*/latest.json"))
    if not candidates:
        return None
    candidates.sort(key=lambda p: str(p).replace("\\", "/"))
    return candidates[-1]


def _pick_latest_markdown_snapshot(reports_dir: Path) -> Path | None:
    final_dir = reports_dir / "final"
    if not final_dir.exists():
        return None

    by_pattern: list[Path] = []
    by_pattern.extend(final_dir.glob("document-*.md"))
    by_pattern.extend(final_dir.glob("????-??-??.md"))
    if not by_pattern:
        return None
    by_pattern.sort(key=lambda p: p.name)
    return by_pattern[-1]


def _load_input_payload(reports_dir: Path) -> tuple[dict[str, Any], Path]:
    # Input whitelist (strict): reports/final/latest.md only.
    p1 = reports_dir / "final" / "latest.md"
    if p1.exists():
        return _load_from_markdown(p1), p1

    raise ValidationError("markdown input not found: expected reports/final/latest.md")


def _read_dossier(root_dir: Path, dossier_path: str | None) -> dict[str, Any] | None:
    if not dossier_path:
        return None
    path = Path(dossier_path)
    if not path.is_absolute():
        path = root_dir / dossier_path
    if not path.exists():
        return None
    try:
        return _read_json(path)
    except Exception:
        return None


def load_latest_report(reports_dir: Path) -> tuple[str, list[NewsRecord]]:
    data, source_path = _load_input_payload(reports_dir)
    if "agent_feed" not in data or not isinstance(data["agent_feed"], list):
        raise ValidationError(f"input payload missing agent_feed[]: {source_path}")

    run_date = str(data.get("date", "unknown-date"))
    records: list[NewsRecord] = []

    for item in data["agent_feed"]:
        article_id = str(item.get("article_id", "")).strip()
        if not article_id:
            continue

        dossier = _read_dossier(reports_dir.parent, item.get("dossier_path"))
        full_text = str(item.get("full_text", "") or "")
        if dossier:
            full_text = str(dossier.get("full_text") or dossier.get("content") or full_text)

        records.append(
            NewsRecord(
                article_id=article_id,
                title=str(item.get("title", "")),
                summary=str(item.get("summary", "")),
                full_text=full_text,
                source=str(item.get("source", "")),
                category=str(item.get("category", "")),
                cluster_id=str(item.get("cluster_id", "")),
                importance_score=float(item.get("importance_score", 0.0) or 0.0),
                url=str(item.get("url", "")),
                publish_time=str(item.get("publish_time", "")),
                dossier_path=item.get("dossier_path"),
                dossier=dossier,
                related_articles=list(item.get("related_articles", []) or []),
            )
        )

    return run_date, records
