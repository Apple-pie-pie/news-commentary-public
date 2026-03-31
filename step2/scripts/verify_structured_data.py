from __future__ import annotations

import json
from pathlib import Path
import re


REQUIRED_FIELDS = [
    "article_id",
    "title",
    "summary",
    "full_text",
    "source",
    "category",
    "cluster_id",
    "importance_score",
    "url",
    "publish_time",
]


def _extract_last_json_block(markdown_text: str) -> dict:
    matches = re.findall(r"```json\s*(\{[\s\S]*?\})\s*```", markdown_text, flags=re.IGNORECASE)
    if not matches:
        raise ValueError("markdown input missing trailing json code block")
    return json.loads(matches[-1])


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
    candidates: list[Path] = []
    candidates.extend(final_dir.glob("document-*.md"))
    candidates.extend(final_dir.glob("????-??-??.md"))
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.name)
    return candidates[-1]


def _load_input_payload(reports_dir: Path) -> tuple[dict, Path]:
    p1 = reports_dir / "final" / "latest.md"
    if p1.exists():
        return _extract_last_json_block(p1.read_text(encoding="utf-8")), p1

    raise FileNotFoundError("markdown input not found: expected reports/final/latest.md")


def main() -> None:
    reports_dir = Path("reports")
    data, source = _load_input_payload(reports_dir)
    feed = data.get("agent_feed", [])

    if not isinstance(feed, list):
        raise SystemExit("invalid input: agent_feed must be a list")

    missing = []
    for i, item in enumerate(feed):
        for field in REQUIRED_FIELDS:
            if field not in item:
                missing.append((i, field))

    if missing:
        for row in missing:
            print(f"missing: idx={row[0]} field={row[1]}")
        raise SystemExit(1)

    print(f"ok: validated {len(feed)} items from {source}")


if __name__ == "__main__":
    main()
