from __future__ import annotations

import html
import os
import sys
import uuid
from datetime import datetime, UTC
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agent_pipeline.agent_a import run_agent_a
from app.agent_pipeline.agent_b import run_agent_b
from app.agent_pipeline.debate import run_cross_critique, run_revised_analysis
from app.agent_pipeline.hf_client import HFClient
from app.agent_pipeline.loader import load_latest_report
from app.agent_pipeline.logging_utils import write_json, write_markdown
from app.agent_pipeline.main import _build_report_level_item, _translate_text
from app.agent_pipeline.normalizer import normalize_records
from app.agent_pipeline.router import route_news
from app.agent_pipeline.schemas import NormalizedNews
from app.common.settings import load_settings


def _build_index_html(title: str, files: list[Path]) -> str:
    links = "\n".join(
        [f'<li><a href="{html.escape(p.name)}" target="_blank">{html.escape(p.name)}</a></li>' for p in files]
    )
    return (
        "<html><head><meta charset=\"utf-8\"><title>AB Round1</title></head><body>"
        f"<h1>{html.escape(title)}</h1>"
        "<p>Artifacts:</p>"
        f"<ul>{links}</ul>"
        "</body></html>"
    )


def main() -> None:
    settings = load_settings(ROOT)

    run_id = datetime.now(UTC).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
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
        raise RuntimeError("No items available for round1 run")

    report_item = _build_report_level_item(selected_items, run_date)
    report_id = report_item.record.article_id

    run_output_dir = settings.runtime.output_dir / "agent_runs" / run_date / run_id
    run_output_dir.mkdir(parents=True, exist_ok=True)

    client = HFClient(
        timeout_seconds=settings.runtime.timeout_seconds,
        max_retries=settings.runtime.max_retries,
    )

    # 1) Translation input
    skip_input_translation = os.getenv("PIPELINE_SKIP_INPUT_TRANSLATION", "0") == "1"
    if skip_input_translation:
        translated_input_en = report_item.analysis_input_text
        target_lang = "Chinese"
    else:
        translated_input_en = _translate_text(
            client=client,
            model_name=settings.models.agent_c,
            temperature=settings.models.temp_c,
            text=report_item.analysis_input_text,
            source_lang="Chinese",
            target_lang="English",
        )
        target_lang = "English"

    translation_md = (
        f"# {report_id}.translation_input\n\n"
        "- source_lang: Chinese\n"
        f"- target_lang: {target_lang}\n"
        f"- translation_skipped: {skip_input_translation}\n\n"
        "## translated_text\n\n"
        f"{translated_input_en}\n"
    )
    write_markdown(run_output_dir / f"{report_id}.translation_input.md", translation_md)

    translated_item = NormalizedNews(
        record=report_item.record,
        analysis_input_text=translated_input_en,
        normalized_related=report_item.normalized_related,
    )

    # 2) A initial
    a_initial = run_agent_a(
        client=client,
        item=translated_item,
        model_name=settings.models.agent_a,
        temperature=settings.models.temp_a,
        schema_path=ROOT / "configs" / "schemas" / "hot_analysis.schema.json",
        prompt_path=ROOT / "configs" / "prompts" / "agent_a.md",
    )
    write_json(run_output_dir / f"{report_id}.a_initial.json", a_initial)
    if a_initial.get("_md_output"):
        write_markdown(run_output_dir / f"{report_id}.a_initial.md", a_initial["_md_output"])

    client.release_memory()

    # 3) B initial
    b_initial = run_agent_b(
        client=client,
        item=translated_item,
        model_name=settings.models.agent_b,
        temperature=settings.models.temp_b,
        schema_path=ROOT / "configs" / "schemas" / "novelty_analysis.schema.json",
        prompt_path=ROOT / "configs" / "prompts" / "agent_b.md",
    )
    write_json(run_output_dir / f"{report_id}.b_initial.json", b_initial)
    if b_initial.get("_md_output"):
        write_markdown(run_output_dir / f"{report_id}.b_initial.md", b_initial["_md_output"])

    # 4) Round 1 critique + revision
    prompts_root = ROOT / "configs" / "prompts"
    schemas_root = ROOT / "configs" / "schemas"

    critique_a_to_b_prompt = (prompts_root / "critique_a_to_b.md").read_text(encoding="utf-8")
    critique_b_to_a_prompt = (prompts_root / "critique_b_to_a.md").read_text(encoding="utf-8")
    revise_a_prompt = (prompts_root / "revise_a.md").read_text(encoding="utf-8")
    revise_b_prompt = (prompts_root / "revise_b.md").read_text(encoding="utf-8")

    a_critique_b = run_cross_critique(
        client=client,
        model_name=settings.models.agent_a,
        temperature=settings.models.temp_a,
        report_id=report_id,
        self_role_prompt=critique_a_to_b_prompt,
        target_output=b_initial,
        critique_schema_path=schemas_root / "critique.schema.json",
        use_system_prompt=True,
    )
    write_json(run_output_dir / f"{report_id}.round1.a_critique_b.json", a_critique_b)
    if a_critique_b.get("_md_output"):
        write_markdown(run_output_dir / f"{report_id}.round1.a_critique_b.md", a_critique_b["_md_output"])

    b_critique_a = run_cross_critique(
        client=client,
        model_name=settings.models.agent_b,
        temperature=settings.models.temp_b,
        report_id=report_id,
        self_role_prompt=critique_b_to_a_prompt,
        target_output=a_initial,
        critique_schema_path=schemas_root / "critique.schema.json",
        use_system_prompt=False,
    )
    write_json(run_output_dir / f"{report_id}.round1.b_critique_a.json", b_critique_a)
    if b_critique_a.get("_md_output"):
        write_markdown(run_output_dir / f"{report_id}.round1.b_critique_a.md", b_critique_a["_md_output"])

    a_revision = run_revised_analysis(
        client=client,
        model_name=settings.models.agent_a,
        temperature=settings.models.temp_a,
        report_id=report_id,
        analysis_input_text=translated_item.analysis_input_text,
        own_latest_output=a_initial,
        peer_latest_output=b_initial,
        own_received_critique=b_critique_a,
        own_critique_to_peer=a_critique_b,
        revise_prompt=revise_a_prompt,
        analysis_schema_path=schemas_root / "hot_analysis.schema.json",
        use_system_prompt=True,
        round_index=1,
    )
    write_json(run_output_dir / f"{report_id}.round1.a_revision.json", a_revision)
    if a_revision.get("_md_output"):
        write_markdown(run_output_dir / f"{report_id}.round1.a_revision.md", a_revision["_md_output"])

    b_revision = run_revised_analysis(
        client=client,
        model_name=settings.models.agent_b,
        temperature=settings.models.temp_b,
        report_id=report_id,
        analysis_input_text=translated_item.analysis_input_text,
        own_latest_output=b_initial,
        peer_latest_output=a_initial,
        own_received_critique=a_critique_b,
        own_critique_to_peer=b_critique_a,
        revise_prompt=revise_b_prompt,
        analysis_schema_path=schemas_root / "novelty_analysis.schema.json",
        use_system_prompt=False,
        round_index=1,
    )
    write_json(run_output_dir / f"{report_id}.round1.b_revision.json", b_revision)
    if b_revision.get("_md_output"):
        write_markdown(run_output_dir / f"{report_id}.round1.b_revision.md", b_revision["_md_output"])

    files = [
        run_output_dir / f"{report_id}.translation_input.md",
        run_output_dir / f"{report_id}.a_initial.md",
        run_output_dir / f"{report_id}.b_initial.md",
        run_output_dir / f"{report_id}.round1.a_critique_b.md",
        run_output_dir / f"{report_id}.round1.b_critique_a.md",
        run_output_dir / f"{report_id}.round1.a_revision.md",
        run_output_dir / f"{report_id}.round1.b_revision.md",
    ]
    files = [p for p in files if p.exists()]

    index_html = run_output_dir / "ab_round1_index.html"
    index_html.write_text(_build_index_html(f"AB Round1 {run_id}", files), encoding="utf-8")

    print(f"run_id={run_id}")
    print(f"run_output_dir={run_output_dir}")
    print(f"index_html={index_html}")
    for p in files:
        print(f"artifact={p}")


if __name__ == "__main__":
    main()
