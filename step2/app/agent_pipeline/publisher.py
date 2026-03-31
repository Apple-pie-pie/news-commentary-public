from __future__ import annotations

import json
from datetime import datetime
import html
from pathlib import Path

from app.agent_pipeline.logging_utils import write_json


def _simple_markdown_to_html(md: str) -> str:
    lines = md.splitlines()
    html_lines: list[str] = ["<html><body>"]
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("# "):
            html_lines.append(f"<h1>{html.escape(stripped[2:])}</h1>")
        elif stripped.startswith("## "):
            html_lines.append(f"<h2>{html.escape(stripped[3:])}</h2>")
        elif stripped.startswith("- "):
            html_lines.append(f"<li>{html.escape(stripped[2:])}</li>")
        elif not stripped:
            html_lines.append("<br/>")
        else:
            html_lines.append(f"<p>{html.escape(stripped)}</p>")
    html_lines.append("</body></html>")
    return "\n".join(html_lines)


def publish_final_report(
    output_root: Path,
    run_date: str,
    run_id: str,
    final_report: dict,
    analyzed_article_ids: list[str],
    readable_text: str = "",
) -> dict[str, str]:
    final_dir = output_root / "final_reports"
    final_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.utcnow().strftime("%Y%m%dT%H%M%S")
    latest_md_path = final_dir / "latest.md"
    permanent_ts_path = final_dir / f"document-{ts}.md"
    permanent_run_path = final_dir / f"document-{run_id}.md"
    date_snapshot_path = final_dir / f"{run_date}.md"
    latest_text_path = final_dir / "latest_readable.txt"
    permanent_ts_text_path = final_dir / f"readable-{ts}.txt"
    permanent_run_text_path = final_dir / f"readable-{run_id}.txt"

    machine_payload = {
        "run_id": run_id,
        "run_date": run_date,
        "analyzed_article_ids": analyzed_article_ids,
        "final_report": final_report,
    }

    md = (
        f"# {final_report.get('headline', 'Daily Deep Analysis')}\n\n"
        f"- date: {run_date}\n"
        f"- run_id: {run_id}\n"
        f"- generated_at: {datetime.utcnow().isoformat()}Z\n"
        f"- analyzed_items: {len(analyzed_article_ids)}\n\n"
        "## Summary\n"
        f"{final_report.get('summary', '')}\n\n"
        "## Body\n"
        f"{final_report.get('body_markdown', '')}\n\n"
        "## Key Consensus\n"
        + "\n".join([f"- {x}" for x in final_report.get("key_consensus", [])])
        + "\n\n## Key Disagreements\n"
        + "\n".join([f"- {x}" for x in final_report.get("key_disagreements", [])])
        + "\n\n## Analyzed Article IDs\n"
        + "\n".join([f"- {x}" for x in analyzed_article_ids])
        + "\n\n## Machine Readable\n"
        + "```json\n"
        + json.dumps(machine_payload, ensure_ascii=False, indent=2)
        + "\n```\n"
    )

    latest_md_path.write_text(md, encoding="utf-8")
    permanent_ts_path.write_text(md, encoding="utf-8")
    permanent_run_path.write_text(md, encoding="utf-8")
    date_snapshot_path.write_text(md, encoding="utf-8")

    # Optional convenience html co-located with markdown latest.
    latest_html_path = final_dir / "latest.html"
    latest_html_path.write_text(_simple_markdown_to_html(md), encoding="utf-8")

    readable = (readable_text or "").strip() or str(final_report.get("body_markdown", ""))
    latest_text_path.write_text(readable, encoding="utf-8")
    permanent_ts_text_path.write_text(readable, encoding="utf-8")
    permanent_run_text_path.write_text(readable, encoding="utf-8")

    return {
        "latest_md": str(latest_md_path),
        "permanent_ts_md": str(permanent_ts_path),
        "permanent_run_md": str(permanent_run_path),
        "date_snapshot_md": str(date_snapshot_path),
        "latest_html": str(latest_html_path),
        "latest_readable_txt": str(latest_text_path),
        "permanent_ts_readable_txt": str(permanent_ts_text_path),
        "permanent_run_readable_txt": str(permanent_run_text_path),
    }
