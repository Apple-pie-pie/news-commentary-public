from __future__ import annotations

import html
import json
import os
import re
import sys
import uuid
from datetime import datetime, UTC
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agent_pipeline.agent_a import run_agent_a
from app.agent_pipeline.agent_b import _split_input_batches
from app.agent_pipeline.hf_client import HFClient
from app.agent_pipeline.loader import load_latest_report
from app.agent_pipeline.main import _build_report_level_item, _translate_text
from app.agent_pipeline.normalizer import normalize_records
from app.agent_pipeline.router import route_news
from app.agent_pipeline.schemas import NewsRecord, NormalizedNews
from app.common.settings import load_settings


def _load_text_from_md_or_json_block(path: Path) -> str:
    raw = path.read_text(encoding="utf-8")
    fenced = re.search(r"```json\s*([\s\S]*?)\s*```", raw)
    if fenced:
        block = fenced.group(1).strip()
        try:
            obj = json.loads(block)
            if isinstance(obj, dict) and isinstance(obj.get("translated_text"), str):
                return obj["translated_text"].strip()
        except Exception:
            pass
    return raw.strip()


def _report_id_from_path(path: str, run_date: str) -> str:
    m = re.search(r"(ALL_REPORT_[0-9]{8})", path or "")
    if m:
        return m.group(1)
    return f"ALL_REPORT_{run_date.replace('-', '')}"


def _build_index_html(title: str, files: list[Path]) -> str:
    links = "\n".join(
        [f'<li><a href="{html.escape(p.name)}" target="_blank">{html.escape(p.name)}</a></li>' for p in files]
    )
    return (
        "<html><head><meta charset=\"utf-8\"><title>AB Results</title></head><body>"
        f"<h1>{html.escape(title)}</h1>"
        "<p>Artifacts (Markdown):</p>"
        f"<ul>{links}</ul>"
        "</body></html>"
    )


def _strip_json_contract(prompt_text: str) -> str:
    lines = []
    for line in prompt_text.splitlines():
        lower = line.lower()
        if "json" in lower or "schema" in lower:
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def _run_b_md_only(
    *,
    client: HFClient,
    report_id: str,
    text: str,
    model_name: str,
    temperature: float,
    prompt_path: Path,
) -> str:
    base_prompt_raw = prompt_path.read_text(encoding="utf-8")
    base_prompt = _strip_json_contract(base_prompt_raw)

    batches = _split_input_batches(text)
    parts: list[str] = []
    total = len(batches)
    print(f"[B-MD] start report_id={report_id} batches={total}", flush=True)

    def _looks_degenerate(text_out: str) -> bool:
        value = (text_out or "").strip()
        if not value:
            return True
        lines = [x.strip() for x in value.splitlines() if x.strip()]
        if not lines:
            return True
        # Instruction-echo signatures.
        low = value.lower()
        if (
            low.count("use sections") >= 2
            or low.count("output must") >= 2
            or low.count("keep the output") >= 3
            or low.count("each section must") >= 3
        ):
            return True
        # Repetition signatures.
        uniq = len(set(lines))
        if uniq / max(1, len(lines)) < 0.35:
            return True
        top_repeat = max(lines.count(x) for x in set(lines))
        return top_repeat >= 4

    for idx, batch in enumerate(batches, start=1):
        print(f"[B-MD] batch {idx}/{total} generating...", flush=True)
        prompt = (
            f"{base_prompt}\n\n"
            f"Report ID: {report_id}\n"
            f"Part {idx}/{total}\n\n"
            "Write a markdown analysis for this source segment only.\n"
            "Do not repeat task instructions. Do not output meta-guidelines.\n"
            "Required sections: Theme, Evidence Anchors, Why Novel/Anomalous, Market Implications, False-Alarm Risks.\n"
            "Each section should contain concrete content from the source segment.\n\n"
            "=== SOURCE START ===\n"
            f"{batch}\n"
            "=== SOURCE END ==="
        )

        out = ""
        last_err = None
        for attempt in range(4):
            try:
                out = client.chat_text(
                    model=model_name,
                    prompt=prompt,
                    temperature=temperature,
                    use_system_prompt=True,
                    system_prompt="You are a financial novelty and anomaly analyst writing detailed markdown.",
                    generation_overrides={
                        "do_sample": True,
                        "temperature": 0.35,
                        "top_p": 0.85,
                        "repetition_penalty": 1.12,
                        "max_new_tokens": int(os.getenv("PIPELINE_B_MD_MAX_NEW_TOKENS", "4096")),
                    },
                )
                if out.strip() and not _looks_degenerate(out):
                    break
                if attempt < 3:
                    prompt = (
                        f"Report ID: {report_id}\n"
                        f"Part {idx}/{total}\n\n"
                        "Previous output repeated instructions or boilerplate and is invalid.\n"
                        "Regenerate with concrete analysis content only.\n"
                        "Do not output task instructions, templates, examples, code, JSON, or repeated lines.\n"
                        "Output markdown sections only: Theme, Evidence Anchors, Why Novel/Anomalous, Market Implications, False-Alarm Risks.\n\n"
                        "=== SOURCE START ===\n"
                        f"{batch}\n"
                        "=== SOURCE END ==="
                    )
            except Exception as exc:
                last_err = exc
        if not out.strip():
            raise RuntimeError(f"B-MD batch {idx}/{total} empty output: {last_err}")
        if _looks_degenerate(out):
            raise RuntimeError(f"B-MD batch {idx}/{total} degenerate output after retries")

        parts.append(f"## Batch {idx}/{total}\n\n{out.strip()}")

    return "\n\n".join(parts)


def main() -> None:
    settings = load_settings(ROOT)
    run_id = datetime.now(UTC).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]

    input_md_path = os.getenv("PIPELINE_AB_INPUT_MD_PATH", "").strip()

    if input_md_path:
        run_date = os.getenv("PIPELINE_RUN_DATE", datetime.now(UTC).strftime("%Y-%m-%d"))
        report_id = _report_id_from_path(input_md_path, run_date)
        seeded_text = _load_text_from_md_or_json_block(Path(input_md_path))
        record = NewsRecord(
            article_id=report_id,
            title=f"{run_date} AB-only external input",
            summary="AB-only run with external markdown input",
            full_text=seeded_text,
            source="external_md",
            category="ALL",
            cluster_id="ALL",
            importance_score=1.0,
            url="",
            publish_time=run_date,
            dossier_path="",
            related_articles=[],
        )
        report_item = NormalizedNews(record=record, analysis_input_text=seeded_text, normalized_related=[])
    else:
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
            raise RuntimeError("No items available for AB-only run")
        report_item = _build_report_level_item(selected_items, run_date)
        report_id = report_item.record.article_id

    run_output_dir = settings.runtime.output_dir / "agent_runs" / run_date / run_id
    run_output_dir.mkdir(parents=True, exist_ok=True)

    client = HFClient(
        timeout_seconds=settings.runtime.timeout_seconds,
        max_retries=settings.runtime.max_retries,
    )

    if input_md_path:
        analysis_text = report_item.analysis_input_text
        input_mode = "external_md"
    else:
        skip_input_translation = os.getenv("PIPELINE_SKIP_INPUT_TRANSLATION", "0") == "1"
        if skip_input_translation:
            analysis_text = report_item.analysis_input_text
            input_mode = "skip_translation"
        else:
            analysis_text = _translate_text(
                client=client,
                model_name=settings.models.agent_c,
                temperature=settings.models.temp_c,
                text=report_item.analysis_input_text,
                source_lang="Chinese",
                target_lang="English",
            )
            input_mode = "translated"

    translation_md = (
        f"# {report_id}.translation_input\n\n"
        f"- input_mode: {input_mode}\n"
        f"- source_lang: Chinese\n"
        f"- target_lang: {'English' if input_mode in {'translated', 'external_md'} else 'Chinese'}\n"
        f"- input_md_path: {input_md_path}\n\n"
        "## translated_text\n\n"
        f"{analysis_text}\n"
    )
    (run_output_dir / f"{report_id}.translation_input.md").write_text(translation_md, encoding="utf-8")

    translated_item = report_item
    translated_item.analysis_input_text = analysis_text

    run_b_only = os.getenv("PIPELINE_RUN_B_ONLY", "1") == "1"
    a_md_path = None
    if not run_b_only:
        a_initial = run_agent_a(
            client=client,
            item=translated_item,
            model_name=settings.models.agent_a,
            temperature=settings.models.temp_a,
            schema_path=ROOT / "configs" / "schemas" / "hot_analysis.schema.json",
            prompt_path=ROOT / "configs" / "prompts" / "agent_a.md",
        )
        a_md = "# A Initial\n\n```json\n" + json.dumps(a_initial, ensure_ascii=False, indent=2) + "\n```\n"
        a_md_path = run_output_dir / f"{report_id}.a_initial.md"
        a_md_path.write_text(a_md, encoding="utf-8")
        client.release_memory()

    # Hardcoded markdown mode for B: no JSON conversion.
    b_md = _run_b_md_only(
        client=client,
        report_id=report_id,
        text=translated_item.analysis_input_text,
        model_name=settings.models.agent_b,
        temperature=settings.models.temp_b,
        prompt_path=ROOT / "configs" / "prompts" / "agent_b.md",
    )
    b_md_path = run_output_dir / f"{report_id}.b_initial.md"
    b_md_path.write_text("# B Initial (Markdown Only)\n\n" + b_md + "\n", encoding="utf-8")

    files = [run_output_dir / f"{report_id}.translation_input.md"]
    if a_md_path is not None:
        files.append(a_md_path)
    files.append(b_md_path)

    index_html = run_output_dir / "ab_results_index.html"
    index_html.write_text(_build_index_html(f"AB Results {run_id}", files), encoding="utf-8")

    print(f"run_id={run_id}")
    print(f"run_output_dir={run_output_dir}")
    print(f"index_html={index_html}")
    for p in files:
        print(f"artifact={p}")


if __name__ == "__main__":
    main()
