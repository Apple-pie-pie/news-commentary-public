from __future__ import annotations

import os
import sys
import uuid
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agent_pipeline.loader import load_latest_report
from app.agent_pipeline.main import _build_report_level_item, _translate_text
from app.agent_pipeline.normalizer import normalize_records
from app.agent_pipeline.router import route_news
from app.agent_pipeline.hf_client import HFClient
from app.common.settings import load_settings


def main() -> None:
    settings = load_settings(ROOT)

    run_id = datetime.utcnow().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
    run_date, records = load_latest_report(settings.runtime.reports_dir)
    normalized = normalize_records(records)

    routed = route_news(
        normalized,
        top_k=settings.runtime.top_k,
        extra_k=settings.runtime.extra_k,
        max_items=settings.runtime.max_items,
        min_text_length=settings.runtime.min_text_length,
    )

    selected_count = int(os.getenv("PIPELINE_WHOLE_REPORT_ITEMS", "100"))
    if selected_count <= 0:
        selected_count = 100
    selected_items = routed.deep_analysis_items[:selected_count]

    if not selected_items:
        raise RuntimeError("No items available for translation-only run")

    report_item = _build_report_level_item(selected_items, run_date)

    client = HFClient(
        timeout_seconds=settings.runtime.timeout_seconds,
        max_retries=settings.runtime.max_retries,
    )

    translated_input_en = _translate_text(
        client=client,
        model_name=settings.models.agent_c,
        temperature=settings.models.temp_c,
        text=report_item.analysis_input_text,
        source_lang="Chinese",
        target_lang="English",
    )

    out_dir = settings.runtime.output_dir / "agent_runs" / run_date / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    article_id = report_item.record.article_id
    md_payload_path = out_dir / f"{article_id}.translation_input.md"
    md_path = out_dir / f"{article_id}.translation_only_en.md"

    md_payload = (
        f"# {article_id}.translation_input\n\n"
        "- source_lang: Chinese\n"
        "- target_lang: English\n\n"
        "## translated_text\n\n"
        f"{translated_input_en}\n"
    )

    md_payload_path.write_text(md_payload, encoding="utf-8")

    md_path.write_text(translated_input_en, encoding="utf-8")

    print(f"run_id={run_id}")
    print(f"translation_payload={md_payload_path}")
    print(f"translation_text={md_path}")


if __name__ == "__main__":
    main()
