from __future__ import annotations

import json
import os
import time
from pathlib import Path

from app.agent_pipeline.hf_client import HFClient
from app.agent_pipeline.schemas import NormalizedNews


def _split_input_batches(text: str) -> list[str]:
    value = (text or "").strip()
    if not value:
        return [""]

    # If <=0, do not enforce a hard cap. Still batch for model-context safety.
    batch_chars = int(os.getenv("PIPELINE_AB_BATCH_CHARS", "12000"))
    if batch_chars <= 0:
        batch_chars = 12000

    parts = value.split("\n\n")
    batches: list[str] = []
    buf = ""
    for part in parts:
        candidate = part if not buf else f"{buf}\n\n{part}"
        if len(candidate) > batch_chars and buf:
            batches.append(buf)
            buf = part
        else:
            buf = candidate
    if buf:
        batches.append(buf)
    return batches


def run_agent_a(
    client: HFClient,
    item: NormalizedNews,
    model_name: str,
    temperature: float,
    schema_path: Path,
    prompt_path: Path,
) -> dict:
    t0 = time.time()
    schema = client.load_schema(schema_path)
    base_prompt = prompt_path.read_text(encoding="utf-8")
    batches = _split_input_batches(item.analysis_input_text)
    draft_parts: list[str] = []
    total = len(batches)
    print(f"[A] start report_id={item.record.article_id} batches={total}", flush=True)
    for idx, batch in enumerate(batches, start=1):
        batch_t0 = time.time()
        print(f"[A] batch {idx}/{total} generating draft...", flush=True)
        analysis_prompt = (
            f"{base_prompt}\n"
            f"Report ID: {item.record.article_id}\n"
            f"Part {idx}/{total}: Analyze the following news segment:\n{batch}\n"
        )
        draft_parts.append(
            client.chat_text(
                model=model_name,
                prompt=analysis_prompt,
                temperature=temperature,
                use_system_prompt=True,
                system_prompt="You are a financial news hot-topic analyst.",
            )
        )
        print(f"[A] batch {idx}/{total} done in {time.time() - batch_t0:.1f}s", flush=True)

    draft = "\n\n".join(draft_parts)

    md_prompt = (
        "Synthesize the following batch analyses into one detailed markdown report.\n"
        "This is whole-report analysis; if multiple major themes exist, expand each major theme.\n"
        "For each theme include: evidence anchors, mechanism, and market implications.\n"
        "Use headings: Core Judgment, Why Hot, Impact Chain, Market Implications, Counter Risks, Confidence.\n\n"
        f"{draft}"
    )
    print("[A] generating markdown synthesis...", flush=True)
    md_t0 = time.time()
    md_output = client.chat_text(
        model=model_name,
        prompt=md_prompt,
        temperature=temperature,
        use_system_prompt=True,
        system_prompt="You are a financial news hot-topic analyst writing structured markdown.",
    )

    min_chars = max(5000, int(os.getenv("PIPELINE_A_MIN_OUTPUT_CHARS", "5000")))
    expand_retries = int(os.getenv("PIPELINE_AB_EXPAND_RETRIES", "2"))
    current_chars = len(md_output or "")
    for i in range(expand_retries):
        if current_chars >= min_chars:
            break
        print(f"[A] markdown too short ({current_chars} < {min_chars}), expanding {i+1}/{expand_retries}...", flush=True)
        md_output = client.chat_text(
            model=model_name,
            prompt=(
                f"Expand the following markdown analysis to at least {min_chars} characters. "
                "Keep structure, increase evidence linkage and depth.\n\n"
                f"{md_output}"
            ),
            temperature=temperature,
            use_system_prompt=True,
            system_prompt="You are a financial news hot-topic analyst writing detailed markdown.",
        )
        current_chars = len(md_output or "")

    print("[A] lightweight schema validation...", flush=True)
    json_t0 = time.time()
    to_json_prompt = (
        "Convert the following markdown analysis into strict JSON that matches the required schema. "
        "Do not output markdown fences.\n\n"
        f"{md_output}"
    )
    try:
        result = client.chat_json(
            model=model_name,
            prompt=to_json_prompt,
            schema=schema,
            temperature=0.2,
            use_system_prompt=True,
            system_prompt="You are a financial news hot-topic analyst.",
            generation_overrides={
                "max_new_tokens": int(os.getenv("PIPELINE_AB_JSON_MAX_NEW_TOKENS", "12000")),
                "do_sample": False,
            },
        )
    except Exception as exc:
        print(f"[A] json conversion failed, using schema fallback: {exc}", flush=True)
        result = client.build_schema_fallback(prompt=to_json_prompt, schema=schema, preview=md_output)
    result["_md_output"] = md_output
    print(
        f"[A] md done in {time.time() - md_t0:.1f}s, validation in {time.time() - json_t0:.1f}s, total={time.time() - t0:.1f}s",
        flush=True,
    )
    return result
