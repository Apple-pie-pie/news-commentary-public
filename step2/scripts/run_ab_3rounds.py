from __future__ import annotations

import html
import os
import sys
import uuid
from datetime import datetime, UTC
from pathlib import Path

# Built-in runtime defaults for stable full-run execution.
os.environ["PYTORCH_ALLOC_CONF"] = "expandable_segments:True"
os.environ["PIPELINE_ALLOW_SCHEMA_FALLBACK"] = "0"
os.environ["PIPELINE_TRACE_IO"] = "1"
os.environ["PIPELINE_B_BATCH_CHARS"] = "6000"
os.environ["PIPELINE_DISCUSS_PROMPT_MAX_INPUT_CHARS"] = "8000"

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
        "<html><head><meta charset=\"utf-8\"><title>AB 3 Rounds</title></head><body>"
        f"<h1>{html.escape(title)}</h1>"
        "<p>Artifacts:</p>"
        f"<ul>{links}</ul>"
        "</body></html>"
    )


def main() -> None:
    settings = load_settings(ROOT)

    print("[RUN] using embedded defaults:", flush=True)
    print(f"[RUN] PYTORCH_ALLOC_CONF={os.getenv('PYTORCH_ALLOC_CONF')}", flush=True)
    print(f"[RUN] PIPELINE_ALLOW_SCHEMA_FALLBACK={os.getenv('PIPELINE_ALLOW_SCHEMA_FALLBACK')}", flush=True)
    print(f"[RUN] PIPELINE_TRACE_IO={os.getenv('PIPELINE_TRACE_IO')}", flush=True)
    print(f"[RUN] PIPELINE_B_BATCH_CHARS={os.getenv('PIPELINE_B_BATCH_CHARS')}", flush=True)
    print(f"[RUN] PIPELINE_DISCUSS_PROMPT_MAX_INPUT_CHARS={os.getenv('PIPELINE_DISCUSS_PROMPT_MAX_INPUT_CHARS')}", flush=True)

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
        raise RuntimeError("No items available for AB-3round run")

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

    prompts_root = ROOT / "configs" / "prompts"
    schemas_root = ROOT / "configs" / "schemas"

    critique_a_to_b_prompt = (prompts_root / "critique_a_to_b.md").read_text(encoding="utf-8")
    critique_b_to_a_prompt = (prompts_root / "critique_b_to_a.md").read_text(encoding="utf-8")
    revise_a_prompt = (prompts_root / "revise_a.md").read_text(encoding="utf-8")
    revise_b_prompt = (prompts_root / "revise_b.md").read_text(encoding="utf-8")

    current_a = a_initial
    current_b = b_initial

    for round_index in range(1, 4):
        a_critique_b = run_cross_critique(
            client=client,
            model_name=settings.models.agent_a,
            temperature=settings.models.temp_a,
            report_id=report_id,
            self_role_prompt=critique_a_to_b_prompt,
            target_output=current_b,
            critique_schema_path=schemas_root / "critique.schema.json",
            use_system_prompt=True,
        )
        write_json(run_output_dir / f"{report_id}.round{round_index}.a_critique_b.json", a_critique_b)
        if a_critique_b.get("_md_output"):
            write_markdown(run_output_dir / f"{report_id}.round{round_index}.a_critique_b.md", a_critique_b["_md_output"])

        b_critique_a = run_cross_critique(
            client=client,
            model_name=settings.models.agent_b,
            temperature=settings.models.temp_b,
            report_id=report_id,
            self_role_prompt=critique_b_to_a_prompt,
            target_output=current_a,
            critique_schema_path=schemas_root / "critique.schema.json",
            use_system_prompt=False,
        )
        write_json(run_output_dir / f"{report_id}.round{round_index}.b_critique_a.json", b_critique_a)
        if b_critique_a.get("_md_output"):
            write_markdown(run_output_dir / f"{report_id}.round{round_index}.b_critique_a.md", b_critique_a["_md_output"])

        next_a = run_revised_analysis(
            client=client,
            model_name=settings.models.agent_a,
            temperature=settings.models.temp_a,
            report_id=report_id,
            analysis_input_text=translated_item.analysis_input_text,
            own_latest_output=current_a,
            peer_latest_output=current_b,
            own_received_critique=b_critique_a,
            own_critique_to_peer=a_critique_b,
            revise_prompt=revise_a_prompt,
            analysis_schema_path=schemas_root / "hot_analysis.schema.json",
            use_system_prompt=True,
            round_index=round_index,
        )
        write_json(run_output_dir / f"{report_id}.round{round_index}.a_revision.json", next_a)
        if next_a.get("_md_output"):
            write_markdown(run_output_dir / f"{report_id}.round{round_index}.a_revision.md", next_a["_md_output"])

        next_b = run_revised_analysis(
            client=client,
            model_name=settings.models.agent_b,
            temperature=settings.models.temp_b,
            report_id=report_id,
            analysis_input_text=translated_item.analysis_input_text,
            own_latest_output=current_b,
            peer_latest_output=current_a,
            own_received_critique=a_critique_b,
            own_critique_to_peer=b_critique_a,
            revise_prompt=revise_b_prompt,
            analysis_schema_path=schemas_root / "novelty_analysis.schema.json",
            use_system_prompt=False,
            round_index=round_index,
        )
        write_json(run_output_dir / f"{report_id}.round{round_index}.b_revision.json", next_b)
        if next_b.get("_md_output"):
            write_markdown(run_output_dir / f"{report_id}.round{round_index}.b_revision.md", next_b["_md_output"])

        current_a = next_a
        current_b = next_b

    # Build manifest for final inspection
    all_files = sorted([p for p in run_output_dir.glob("*.md") if p.is_file()], key=lambda p: p.name)
    manifest_lines = ["# Artifact Manifest", "", f"- report_id: {report_id}", f"- run_id: {run_id}", "", "## Files"]
    for p in all_files:
        size = p.stat().st_size
        manifest_lines.append(f"- {p.name} ({size} bytes)")
    manifest_text = "\n".join(manifest_lines) + "\n"
    write_markdown(run_output_dir / "artifact_manifest.md", manifest_text)

    files = all_files + [run_output_dir / "artifact_manifest.md"]
    index_html = run_output_dir / "ab_3rounds_index.html"
    index_html.write_text(_build_index_html(f"AB 3 Rounds {run_id}", files), encoding="utf-8")

    print(f"run_id={run_id}")
    print(f"run_output_dir={run_output_dir}")
    print(f"index_html={index_html}")
    print(f"manifest={run_output_dir / 'artifact_manifest.md'}")
    for p in files:
        if p.exists():
            print(f"artifact={p}")


if __name__ == "__main__":
    main()
