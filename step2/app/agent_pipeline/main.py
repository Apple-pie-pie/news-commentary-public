from __future__ import annotations

import os
import uuid
import json
from datetime import datetime
import re
from pathlib import Path

from app.agent_pipeline.agent_a import run_agent_a
from app.agent_pipeline.agent_b import run_agent_b
from app.agent_pipeline.agent_d import run_agent_d, validate_deepseek_connection
from app.agent_pipeline.agent_e import run_agent_e
from app.agent_pipeline.debate import run_cross_critique, run_revised_analysis
from app.agent_pipeline.loader import load_latest_report
from app.agent_pipeline.logging_utils import setup_logger, write_json, write_markdown
from app.agent_pipeline.normalizer import normalize_records
from app.agent_pipeline.hf_client import HFClient
from app.agent_pipeline.publisher import publish_final_report
from app.agent_pipeline.router import route_news
from app.agent_pipeline.storage import sync_reports_inputs_from_cos
from app.common.settings import AppSettings
from app.agent_pipeline.schemas import NewsRecord, NormalizedNews


def _load_d_style_reference(root: Path) -> str:
    raw_paths = os.getenv("PIPELINE_D_STYLE_MD_PATHS", "").strip()
    default_parts = [
        "samples/超42亿，跑了！.txt",
        "samples/大模型：超人智能诞生，迈向硅基文明.txt",
        "samples/美伊战争：进展、影响和展望.txt",
        "samples/直线拉升！“涨停潮”来了！.txt",
        "samples/致命返航：伊朗“德纳”号遭美国深海猎杀.txt",
    ]
    parts = [x.strip() for x in raw_paths.split(",") if x.strip()] if raw_paths else list(default_parts)

    # Fallback: if default names mismatch, auto-pick up to 5 style files from samples.
    if not raw_paths:
        resolved_default = []
        for p in parts:
            fp = Path(p)
            if not fp.is_absolute():
                fp = (root / p).resolve()
            if fp.exists() and fp.is_file():
                resolved_default.append(p)
        if not resolved_default:
            sample_dir = (root / "samples").resolve()
            auto_files = []
            if sample_dir.exists() and sample_dir.is_dir():
                auto_files.extend(sorted([x for x in sample_dir.glob("*.txt") if x.is_file()]))
                auto_files.extend(sorted([x for x in sample_dir.glob("*.md") if x.is_file()]))
            parts = [str(x) for x in auto_files[:5]]
    chunks: list[str] = []
    per_file_limit = int(os.getenv("PIPELINE_D_STYLE_PER_FILE_MAX_CHARS", "6000"))
    total_limit = int(os.getenv("PIPELINE_D_STYLE_TOTAL_MAX_CHARS", "30000"))

    for p in parts:
        fp = Path(p)
        if not fp.is_absolute():
            fp = (root / p).resolve()
        if not fp.exists() or not fp.is_file():
            continue
        text = fp.read_text(encoding="utf-8", errors="ignore").strip()
        if not text:
            continue
        snippet = text[:per_file_limit] if per_file_limit > 0 else text
        chunks.append(f"## Style Sample: {fp.name}\n\n{snippet}")
        if sum(len(x) for x in chunks) >= total_limit:
            break

    merged = "\n\n".join(chunks)
    if total_limit > 0:
        merged = merged[:total_limit]
    return merged


def _safe_id(value: str) -> str:
    return re.sub(r"[^0-9A-Za-z_-]", "_", value)


def _date_parts(run_date: str) -> tuple[str, str, str]:
    parts = (run_date or "").split("-")
    if len(parts) == 3 and all(parts):
        return parts[0], parts[1], parts[2]
    now = datetime.utcnow()
    return now.strftime("%Y"), now.strftime("%m"), now.strftime("%d")


def _trim_for_prompt(text: str, max_chars: int = 1200) -> str:
    env_override = os.getenv("PIPELINE_SOURCE_FULL_TEXT_MAX_CHARS")
    if env_override is not None:
        try:
            max_chars = int(env_override)
        except ValueError:
            pass
    value = (text or "").strip()
    if max_chars <= 0:
        return value
    return value if len(value) <= max_chars else value[:max_chars]


def _build_report_level_item(items: list[NormalizedNews], run_date: str) -> NormalizedNews:
    chunks: list[str] = []
    for i, item in enumerate(items, 1):
        rec = item.record
        chunks.append(
            "\n".join(
                [
                    f"[{i}] article_id={rec.article_id}",
                    f"title={rec.title}",
                    f"category={rec.category}",
                    f"cluster_id={rec.cluster_id}",
                    f"source={rec.source}",
                    f"summary={rec.summary}",
                    f"full_text={_trim_for_prompt(rec.full_text)}",
                ]
            )
        )
    merged_text = "\n\n".join(chunks)

    record = NewsRecord(
        article_id=f"ALL_REPORT_{run_date.replace('-', '')}",
        title=f"{run_date} 全量新闻联动分析",
        summary=f"整份报告联合分析，样本数={len(items)}",
        full_text=merged_text,
        source="aggregated",
        category="ALL",
        cluster_id="ALL",
        importance_score=1.0,
        url="",
        publish_time=run_date,
        dossier_path="",
        related_articles=[],
    )
    return NormalizedNews(record=record, analysis_input_text=merged_text, normalized_related=[])


def _translate_text(
    client: HFClient,
    model_name: str,
    temperature: float,
    text: str,
    source_lang: str,
    target_lang: str,
) -> str:
    if source_lang.lower().startswith(target_lang.lower()):
        return text

    def _contains_cjk(s: str) -> bool:
        return re.search(r"[\u4e00-\u9fff]", s or "") is not None

    enforce_english_only = os.getenv("PIPELINE_ENGLISH_ONLY_CHECK", "1") == "1"
    rewrite_retries = max(1, int(os.getenv("PIPELINE_ENGLISH_REWRITE_RETRIES", "2")))

    def _lang_code(lang: str) -> str:
        l = (lang or "").lower()
        if l.startswith("chinese"):
            return "zho_Hans"
        if l.startswith("english"):
            return "eng_Latn"
        return "eng_Latn"

    def _translate_with_nllb(full_text: str) -> str:
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

        if not hasattr(_translate_text, "_nllb_cache"):
            _translate_text._nllb_cache = {}
        cache = _translate_text._nllb_cache

        if model_name not in cache:
            tok = AutoTokenizer.from_pretrained(model_name, use_fast=False)
            mdl = AutoModelForSeq2SeqLM.from_pretrained(model_name, torch_dtype="auto", device_map="auto")
            cache[model_name] = (tok, mdl)
        tokenizer, mdl = cache[model_name]

        src_code = _lang_code(source_lang)
        tgt_code = _lang_code(target_lang)
        tokenizer.src_lang = src_code

        # Compatibility across tokenizer versions:
        # some expose lang_code_to_id, others only convert_tokens_to_ids/get_lang_id.
        forced_bos = None
        lang_map = getattr(tokenizer, "lang_code_to_id", None)
        if isinstance(lang_map, dict):
            forced_bos = lang_map.get(tgt_code)
        if forced_bos is None and hasattr(tokenizer, "convert_tokens_to_ids"):
            try:
                token_id = tokenizer.convert_tokens_to_ids(tgt_code)
                unk_id = getattr(tokenizer, "unk_token_id", None)
                if isinstance(token_id, int) and token_id >= 0 and token_id != unk_id:
                    forced_bos = token_id
            except Exception:
                pass
        if forced_bos is None and hasattr(tokenizer, "get_lang_id"):
            try:
                token_id = tokenizer.get_lang_id(tgt_code)
                if isinstance(token_id, int) and token_id >= 0:
                    forced_bos = token_id
            except Exception:
                pass

        if forced_bos is None:
            raise RuntimeError(f"NLLB unsupported target language code: {tgt_code}")

        max_chars = int(os.getenv("PIPELINE_C_NLLB_CHUNK_CHARS", "1200"))
        max_new_tokens = int(os.getenv("PIPELINE_C_NLLB_MAX_NEW_TOKENS", "1024"))
        parts: list[str] = []
        buf = ""
        for para in (full_text or "").split("\n\n"):
            cand = para if not buf else f"{buf}\n\n{para}"
            if len(cand) > max_chars and buf:
                parts.append(buf)
                buf = para
            else:
                buf = cand
        if buf:
            parts.append(buf)

        outs: list[str] = []
        for part in parts:
            encoded = tokenizer(part, return_tensors="pt", truncation=True, max_length=1024)
            try:
                device = next(mdl.parameters()).device
                encoded = {k: v.to(device) for k, v in encoded.items()}
            except Exception:
                pass
            generated = mdl.generate(
                **encoded,
                forced_bos_token_id=forced_bos,
                max_new_tokens=max_new_tokens,
                do_sample=False,
            )
            outs.append(tokenizer.batch_decode(generated, skip_special_tokens=True)[0].strip())

        return "\n\n".join([x for x in outs if x])

    def _translate_once(segment: str) -> str:
        if "facebook/nllb-200-distilled-600m" in model_name.lower():
            translated = _translate_with_nllb(segment)
            return translated

        prompt = (
            f"Translate the following segment into {target_lang}. "
            "Output translated text only, without explanations.\n\n"
            f"{segment}"
        )

        generation_overrides = None
        if "HY-MT" in model_name:
            generation_overrides = {
                "top_k": 20,
                "top_p": 0.6,
                "repetition_penalty": 1.05,
                "temperature": 0.7,
                "do_sample": True,
                "max_new_tokens": int(os.getenv("PIPELINE_C_MAX_NEW_TOKENS", "4096")),
            }

        translated = client.chat_text(
            model=model_name,
            prompt=prompt,
            temperature=temperature,
            use_system_prompt=False,
            generation_overrides=generation_overrides,
        )

        # Clean-up pass: enforce English-only output for A/B inputs.
        if target_lang.lower().startswith("english") and enforce_english_only:
            for _ in range(rewrite_retries):
                if not _contains_cjk(translated):
                    break
                cleanup_prompt = (
                    "Rewrite the following content into English only. "
                    "Do not keep any Chinese characters, Chinese punctuation, or mixed-language phrases. "
                    "Keep structure and factual content. Output only rewritten text.\n\n"
                    f"{translated}"
                )
                translated = client.chat_text(
                    model=model_name,
                    prompt=cleanup_prompt,
                    temperature=0.0,
                    use_system_prompt=False,
                    generation_overrides=generation_overrides,
                )

            if _contains_cjk(translated):
                # Do one more targeted pass: only translate remaining Chinese fragments.
                targeted_prompt = (
                    "Translate only the remaining Chinese fragments in the following mixed-language text into English. "
                    "Keep existing English text unchanged, preserve original structure and ordering, "
                    "and output the full rewritten text only.\n\n"
                    f"{translated}"
                )
                translated = client.chat_text(
                    model=model_name,
                    prompt=targeted_prompt,
                    temperature=0.0,
                    use_system_prompt=False,
                    generation_overrides=generation_overrides,
                )

                # Soft fallback: do not hard-fail here; return best effort text.

        return translated

    # HY-MT on very long prompts may return empty generation; chunk to improve stability.
    if len(text) > 4000:
        chunks: list[str] = []
        buf = ""
        for part in text.split("\n\n"):
            candidate = part if not buf else f"{buf}\n\n{part}"
            if len(candidate) > 3500 and buf:
                chunks.append(buf)
                buf = part
            else:
                buf = candidate
        if buf:
            chunks.append(buf)

        translated_parts = [_translate_once(chunk) for chunk in chunks]
        return "\n\n".join(translated_parts)

    return _translate_once(text)


def run_pipeline(settings: AppSettings) -> dict:
    run_id = datetime.utcnow().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
    log_file = settings.runtime.output_dir / "logs" / f"pipeline-{run_id}.log"
    logger = setup_logger(log_file)

    logger.info("pipeline started run_id=%s", run_id)
    require_deepseek = os.getenv("PIPELINE_REQUIRE_DEEPSEEK", "1") == "1"
    if require_deepseek:
        try:
            validate_deepseek_connection(
                deepseek_api_base=settings.models.deepseek_api_base,
                deepseek_api_key=settings.models.deepseek_api_key,
            )
            logger.info("deepseek preflight passed")
        except Exception as exc:
            logger.exception("deepseek preflight failed; no downgrade allowed")
            raise RuntimeError(f"deepseek_preflight_failed: {exc}") from exc
    sync_from_cos = os.getenv("PIPELINE_SYNC_FROM_COS", "0") == "1"
    if sync_from_cos:
        try:
            sync_result = sync_reports_inputs_from_cos(settings.runtime.reports_dir)
            logger.info(
                "cos input sync done bucket=%s downloaded=%s skipped=%s",
                sync_result.get("bucket"),
                sync_result.get("downloaded_count"),
                sync_result.get("skipped_optional"),
            )
        except Exception as exc:
            logger.exception("cos input sync failed")
            raise RuntimeError(f"cos_input_sync_failed: {exc}") from exc

    run_date, records = load_latest_report(settings.runtime.reports_dir)
    normalized = normalize_records(records)

    route = route_news(
        normalized,
        top_k=settings.runtime.top_k,
        extra_k=settings.runtime.extra_k,
        max_items=settings.runtime.max_items,
        min_text_length=settings.runtime.min_text_length,
    )

    client = HFClient(
        timeout_seconds=settings.runtime.timeout_seconds,
        max_retries=settings.runtime.max_retries,
    )

    root = settings.root_dir
    schemas_root = root / "configs" / "schemas"
    prompts_root = root / "configs" / "prompts"

    run_output_dir = settings.runtime.output_dir / "agent_runs" / run_date / run_id
    run_output_dir.mkdir(parents=True, exist_ok=True)

    year, month, day = _date_parts(run_date)
    day_root = settings.runtime.output_dir / "structured" / year / month / day
    reports_dir = day_root / "reports" / run_date
    day_root.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    per_item_results: list[dict] = []
    analyzed_report_ids: list[str] = []

    all_items = route.deep_analysis_items
    total_items = len(all_items)
    logger.info("deep-analysis source items=%s", total_items)
    if total_items == 0:
        raise RuntimeError("No items available for whole-report analysis")

    selected_count = int(os.getenv("PIPELINE_WHOLE_REPORT_ITEMS", "100"))
    if selected_count <= 0:
        selected_count = 100
    selected_items = all_items[:selected_count]
    logger.info("whole-report selected source items=%s", len(selected_items))

    analysis_items = [_build_report_level_item(selected_items, run_date)]
    logger.info("whole-report mode enabled, analysis items=%s", len(analysis_items))

    # Agent E must compare only against original news summary/full_text (source of truth).
    original_news_reference_zh = "\n\n".join(
        [
            "\n".join(
                [
                    f"[{i}] article_id={x.record.article_id}",
                    f"title={x.record.title}",
                    f"source={x.record.source}",
                    f"summary={x.record.summary}",
                    "full_text:",
                    str(x.record.full_text or ""),
                ]
            )
            for i, x in enumerate(selected_items, start=1)
        ]
    )

    for idx, item in enumerate(analysis_items, start=1):
        report_id = item.record.article_id
        logger.info("processing report %s/%s report_id=%s", idx, len(analysis_items), report_id)
        result: dict = {"report_id": report_id, "status": "ok"}

        # Step 1: translate whole source report to English for A/B input.
        try:
            skip_input_translation = os.getenv("PIPELINE_SKIP_INPUT_TRANSLATION", "0") == "1"
            if skip_input_translation:
                translated_input_en = item.analysis_input_text
            else:
                translated_input_en = _translate_text(
                    client=client,
                    model_name=settings.models.agent_c,
                    temperature=settings.models.temp_c,
                    text=item.analysis_input_text,
                    source_lang="Chinese",
                    target_lang="English",
                )
            keep_source_text = os.getenv("PIPELINE_KEEP_TRANSLATION_SOURCE_TEXT", "0") == "1"
            translation_artifact = {
                "source_lang": "Chinese",
                "target_lang": "Chinese" if skip_input_translation else "English",
                "translation_skipped": skip_input_translation,
                "translated_text": translated_input_en,
            }
            if keep_source_text:
                translation_artifact["source_text"] = item.analysis_input_text
            write_json(run_output_dir / f"{report_id}.translation_input.json", translation_artifact)
            translated_item = NormalizedNews(
                record=item.record,
                analysis_input_text=translated_input_en,
                normalized_related=item.normalized_related,
            )
        except Exception as exc:
            logger.exception("input translation failed report_id=%s", report_id)
            raise RuntimeError(f"translation_failed report_id={report_id}: {exc}") from exc

        try:
            a_initial = run_agent_a(
                client=client,
                item=translated_item,
                model_name=settings.models.agent_a,
                temperature=settings.models.temp_a,
                schema_path=schemas_root / "hot_analysis.schema.json",
                prompt_path=prompts_root / "agent_a.md",
            )
            result["a_initial"] = a_initial
            write_json(run_output_dir / f"{report_id}.a_initial.json", a_initial)
            if a_initial.get("_md_output"):
                write_markdown(run_output_dir / f"{report_id}.a_initial.md", a_initial["_md_output"])
            client.release_memory()
        except Exception as exc:
            logger.exception("agent A failed report_id=%s, using schema fallback", report_id)
            a_schema = client.load_schema(schemas_root / "hot_analysis.schema.json")
            a_initial = client.build_schema_fallback(
                prompt=f"Report ID: {report_id}\nAgent A initial fallback",
                schema=a_schema,
                preview=str(exc),
            )
            result["a_initial"] = a_initial
            write_json(run_output_dir / f"{report_id}.a_initial.json", a_initial)
            client.release_memory()

        try:
            b_initial = run_agent_b(
                client=client,
                item=translated_item,
                model_name=settings.models.agent_b,
                temperature=settings.models.temp_b,
                schema_path=schemas_root / "novelty_analysis.schema.json",
                prompt_path=prompts_root / "agent_b.md",
            )
            result["b_initial"] = b_initial
            write_json(run_output_dir / f"{report_id}.b_initial.json", b_initial)
            if b_initial.get("_md_output"):
                write_markdown(run_output_dir / f"{report_id}.b_initial.md", b_initial["_md_output"])
        except Exception as exc:
            logger.exception("agent B failed report_id=%s, using schema fallback", report_id)
            b_schema = client.load_schema(schemas_root / "novelty_analysis.schema.json")
            b_initial = client.build_schema_fallback(
                prompt=f"Report ID: {report_id}\nAgent B initial fallback",
                schema=b_schema,
                preview=str(exc),
            )
            result["b_initial"] = b_initial
            write_json(run_output_dir / f"{report_id}.b_initial.json", b_initial)

        # Debate stage (fail-fast): any failure aborts current pipeline run.
        try:
            critique_a_to_b_prompt = (prompts_root / "critique_a_to_b.md").read_text(encoding="utf-8")
            critique_b_to_a_prompt = (prompts_root / "critique_b_to_a.md").read_text(encoding="utf-8")
            revise_a_prompt = (prompts_root / "revise_a.md").read_text(encoding="utf-8")
            revise_b_prompt = (prompts_root / "revise_b.md").read_text(encoding="utf-8")
            rounds: list[dict] = []
            current_a = a_initial
            current_b = b_initial

            for round_index in range(1, 4):
                logger.info(
                    "report %s/%s report_id=%s debate round %s/3",
                    idx,
                    len(analysis_items),
                    report_id,
                    round_index,
                )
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

                round_row = {
                    "round": round_index,
                    "a_critique_b": a_critique_b,
                    "b_critique_a": b_critique_a,
                    "a_revision": next_a,
                    "b_revision": next_b,
                }
                rounds.append(round_row)

                write_json(run_output_dir / f"{report_id}.round{round_index}.a_critique_b.json", a_critique_b)
                write_json(run_output_dir / f"{report_id}.round{round_index}.b_critique_a.json", b_critique_a)
                write_json(run_output_dir / f"{report_id}.round{round_index}.a_revision.json", next_a)
                write_json(run_output_dir / f"{report_id}.round{round_index}.b_revision.json", next_b)
                if a_critique_b.get("_md_output"):
                    write_markdown(run_output_dir / f"{report_id}.round{round_index}.a_critique_b.md", a_critique_b["_md_output"])
                if b_critique_a.get("_md_output"):
                    write_markdown(run_output_dir / f"{report_id}.round{round_index}.b_critique_a.md", b_critique_a["_md_output"])
                if next_a.get("_md_output"):
                    write_markdown(run_output_dir / f"{report_id}.round{round_index}.a_revision.md", next_a["_md_output"])
                if next_b.get("_md_output"):
                    write_markdown(run_output_dir / f"{report_id}.round{round_index}.b_revision.md", next_b["_md_output"])

                current_a = next_a
                current_b = next_b

            result["debate_rounds"] = rounds
            result["a_final"] = current_a
            result["b_final"] = current_b
            logger.info("report %s/%s report_id=%s debate completed", idx, len(analysis_items), report_id)
        except Exception as exc:
            logger.exception("debate failed report_id=%s", report_id)
            raise RuntimeError(f"debate_failed report_id={report_id}: {exc}") from exc

        per_item_results.append(result)
        analyzed_report_ids.append(report_id)

        report_dossier = {
            "run_id": run_id,
            "run_date": run_date,
            "report_id": report_id,
            "article_id": report_id,
            "scope": "whole_report",
            "title": item.record.title,
            "summary": item.record.summary,
            "source": item.record.source,
            "category": item.record.category,
            "cluster_id": item.record.cluster_id,
            "importance_score": item.record.importance_score,
            "url": item.record.url,
            "publish_time": item.record.publish_time,
            "full_text": item.record.full_text,
            "related_articles": item.record.related_articles,
            "a_initial": result.get("a_initial"),
            "b_initial": result.get("b_initial"),
            "debate_rounds": result.get("debate_rounds", []),
            "a_final": result.get("a_final"),
            "b_final": result.get("b_final"),
        }
        write_json(reports_dir / f"report_{_safe_id(report_id)}.json", report_dossier)

    # Step 2: translate synthesis bundle to Chinese before DeepSeek writing.
    synthesis_input_zh = ""
    readable_text_zh = ""
    readable_text_zh_draft = ""
    logger.info("starting synthesis translation for Agent D...")
    try:
        synthesis_input = per_item_results[0] if per_item_results else {}
        synthesis_input_text = (
            "# Whole-Report Synthesis Input\n\n"
            "```json\n"
            + json.dumps(synthesis_input, ensure_ascii=False, indent=2)
            + "\n```\n"
        )
        synthesis_input_zh = _translate_text(
            client=client,
            model_name=settings.models.agent_c,
            temperature=settings.models.temp_c,
            text=synthesis_input_text,
            source_lang="English",
            target_lang="Chinese",
        )
        (run_output_dir / "synthesis_input_zh.md").write_text(synthesis_input_zh, encoding="utf-8")
    except Exception as exc:
        logger.exception("synthesis translation failed, fallback to raw json")
        raise RuntimeError(f"synthesis_translation_failed: {exc}") from exc

    # Step 3: Agent D writes Chinese draft article.
    logger.info("starting Agent D writing via DeepSeek...")
    try:
        d_style_reference = _load_d_style_reference(root)
        if d_style_reference:
            (run_output_dir / "d_style_reference_used.md").write_text(d_style_reference, encoding="utf-8")
        readable_text_zh_draft = run_agent_d(
            deepseek_api_base=settings.models.deepseek_api_base,
            deepseek_api_key=settings.models.deepseek_api_key,
            model_name=settings.models.agent_d,
            temperature=settings.models.temp_d,
            prompt_path=prompts_root / "agent_d.md",
            synthesis_input_zh=synthesis_input_zh,
            run_date=run_date,
            style_reference_zh=d_style_reference,
        )
        (run_output_dir / "final_article_draft_zh.md").write_text(readable_text_zh_draft, encoding="utf-8")
    except Exception as exc:
        logger.exception("agent D failed; no fallback enabled, aborting run")
        raise RuntimeError(f"agent_d_failed: {exc}") from exc

    # Step 4: Agent E fact-checks D output against original news only.
    logger.info("starting Agent E fact-check via DeepSeek...")
    try:
        (run_output_dir / "agent_e_news_reference_zh.md").write_text(original_news_reference_zh, encoding="utf-8")
        readable_text_zh = run_agent_e(
            deepseek_api_base=settings.models.deepseek_api_base,
            deepseek_api_key=settings.models.deepseek_api_key,
            model_name=settings.models.agent_d,
            temperature=settings.models.temp_d,
            prompt_path=prompts_root / "agent_e.md",
            draft_article_zh=readable_text_zh_draft,
            original_news_reference_zh=original_news_reference_zh,
            run_date=run_date,
        )
        (run_output_dir / "final_article_e_checked_zh.md").write_text(readable_text_zh, encoding="utf-8")
        (run_output_dir / "final_article_zh.md").write_text(readable_text_zh, encoding="utf-8")
    except Exception as exc:
        logger.exception("agent E failed; no fallback enabled, aborting run")
        raise RuntimeError(f"agent_e_failed: {exc}") from exc

    final_report = {
        "date": run_date,
        "headline": f"{run_date} Daily Market Analysis",
        "summary": "Final Chinese long-form article generated by Agent D (DeepSeek) from translated synthesis input.",
        "body_markdown": readable_text_zh,
        "key_consensus": ["A/B multi-round reasoning completed"],
        "key_disagreements": ["See run artifacts for detailed debate rounds"],
    }

    write_json(run_output_dir / "final_translation_artifacts.json", {
        "synthesis_input_zh": synthesis_input_zh,
        "final_article_draft_zh": readable_text_zh_draft,
        "final_article_zh": readable_text_zh,
    })

    publish_paths = publish_final_report(
        output_root=settings.runtime.output_dir,
        run_date=run_date,
        run_id=run_id,
        final_report=final_report,
        analyzed_article_ids=analyzed_report_ids,
        readable_text=readable_text_zh,
    )

    machine_latest = {
        "date": run_date,
        "run_id": run_id,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "fetched": len(records),
        "reported": len(analyzed_report_ids),
        "window": {
            "min_publish_time": min([x.record.publish_time for x in selected_items], default=""),
            "max_publish_time": max([x.record.publish_time for x in selected_items], default=""),
        },
        "agent_feed": [
            {
                "article_id": x.record.article_id,
                "title": x.record.title,
                "summary": x.record.summary,
                "full_text": x.record.full_text,
                "source": x.record.source,
                "category": x.record.category,
                "cluster_id": x.record.cluster_id,
                "importance_score": x.record.importance_score,
                "url": x.record.url,
                "publish_time": x.record.publish_time,
                "dossier_path": str(reports_dir / f"report_{_safe_id(report_id)}.json"),
                "related_articles": x.record.related_articles,
            }
            for x in selected_items
        ],
        "final_report": final_report,
    }
    write_json(settings.runtime.output_dir / "structured" / "latest.md", machine_latest)
    write_json(day_root / "latest.md", machine_latest)

    result_meta = {
        "run_id": run_id,
        "fetched": len(records),
        "reported": len(analyzed_report_ids),
        "window": machine_latest["window"],
        "run_date": run_date,
        "paths": publish_paths,
    }
    write_json(day_root / f"result-{run_id}.md", result_meta)

    meta = {
        "run_id": run_id,
        "run_date": run_date,
        "total_records": len(records),
        "deep_items": len(selected_items),
        "brief_items": len(route.brief_items),
        "skipped_items": route.skipped_items,
        "analyzed_items": len(analyzed_report_ids),
        "publish_paths": publish_paths,
        "machine_latest": str(settings.runtime.output_dir / "structured" / "latest.md"),
        "daily_latest": str(day_root / "latest.md"),
        "result_meta": str(day_root / f"result-{run_id}.md"),
        "reports_dir": str(reports_dir),
    }
    write_json(run_output_dir / "run_meta.json", meta)
    write_json(run_output_dir / "per_item_results.json", {"items": per_item_results})

    logger.info("pipeline completed run_id=%s analyzed=%s/%s", run_id, len(analyzed_report_ids), len(analysis_items))
    return meta
