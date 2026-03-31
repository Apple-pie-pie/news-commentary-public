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

    batch_chars = int(os.getenv("PIPELINE_B_BATCH_CHARS", os.getenv("PIPELINE_AB_BATCH_CHARS", "8000")))
    if batch_chars <= 0:
        batch_chars = 8000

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


def _split_half(text: str) -> tuple[str, str]:
    value = (text or "").strip()
    parts = [p for p in value.split("\n\n") if p.strip()]
    if len(parts) <= 1:
        mid = max(1, len(value) // 2)
        return value[:mid], value[mid:]
    mid_idx = len(parts) // 2
    left = "\n\n".join(parts[:mid_idx]).strip()
    right = "\n\n".join(parts[mid_idx:]).strip()
    return left, right


def _generate_with_oom_split(
    *,
    client: HFClient,
    model_name: str,
    temperature: float,
    system_prompt: str,
    base_prompt: str,
    report_id: str,
    batch: str,
    idx_label: str,
    depth: int = 0,
    max_depth: int = 4,
) -> str:
    analysis_prompt = (
        f"{base_prompt}\n"
        f"Report ID: {report_id}\n"
        f"Part {idx_label}: Analyze novelty/anomaly with strict evidence from this news segment:\n"
        f"{batch}\n"
    )
    try:
        return client.chat_text(
            model=model_name,
            prompt=analysis_prompt,
            temperature=temperature,
            use_system_prompt=True,
            system_prompt=system_prompt,
        )
    except Exception as exc:
        msg = str(exc)
        if "OutOfMemoryError" not in msg or depth >= max_depth:
            raise
        left, right = _split_half(batch)
        if not left.strip() or not right.strip() or left == batch or right == batch:
            raise
        print(f"[B] OOM on part {idx_label}, split retry depth={depth+1}", flush=True)
        left_out = _generate_with_oom_split(
            client=client,
            model_name=model_name,
            temperature=temperature,
            system_prompt=system_prompt,
            base_prompt=base_prompt,
            report_id=report_id,
            batch=left,
            idx_label=f"{idx_label}.1",
            depth=depth + 1,
            max_depth=max_depth,
        )
        right_out = _generate_with_oom_split(
            client=client,
            model_name=model_name,
            temperature=temperature,
            system_prompt=system_prompt,
            base_prompt=base_prompt,
            report_id=report_id,
            batch=right,
            idx_label=f"{idx_label}.2",
            depth=depth + 1,
            max_depth=max_depth,
        )
        return f"{left_out}\n\n{right_out}"


def run_agent_b(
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
    print(f"[B] start report_id={item.record.article_id} batches={total}", flush=True)
    for idx, batch in enumerate(batches, start=1):
        batch_t0 = time.time()
        print(f"[B] batch {idx}/{total} generating draft...", flush=True)
        draft_parts.append(
            _generate_with_oom_split(
                client=client,
                model_name=model_name,
                temperature=temperature,
                system_prompt="You are a financial novelty and anomaly analyst.",
                base_prompt=base_prompt,
                report_id=item.record.article_id,
                batch=batch,
                idx_label=f"{idx}/{total}",
            )
        )
        print(f"[B] batch {idx}/{total} done in {time.time() - batch_t0:.1f}s", flush=True)

    draft = "\n\n".join(draft_parts)

    md_prompt = (
        "Synthesize the following batch analyses into one detailed markdown report.\n"
        "This is whole-report analysis; if multiple major themes exist, expand each major theme.\n"
        "For each theme include: novelty anchors, anomaly logic, and implications.\n"
        "Use headings: Core Novelty, What Is Unusual, Broken Prior Beliefs, Historical Comparison, False Alarm Risks, Confidence.\n\n"
        f"{draft}"
    )
    print("[B] generating markdown synthesis...", flush=True)
    md_t0 = time.time()
    md_output = client.chat_text(
        model=model_name,
        prompt=md_prompt,
        temperature=temperature,
        use_system_prompt=True,
        system_prompt="You are a financial novelty and anomaly analyst writing structured markdown.",
    )

    min_chars = max(5000, int(os.getenv("PIPELINE_B_MIN_OUTPUT_CHARS", "5000")))
    expand_retries = int(os.getenv("PIPELINE_AB_EXPAND_RETRIES", "2"))
    current_chars = len(md_output or "")
    for i in range(expand_retries):
        if current_chars >= min_chars:
            break
        print(f"[B] markdown too short ({current_chars} < {min_chars}), expanding {i+1}/{expand_retries}...", flush=True)
        md_output = client.chat_text(
            model=model_name,
            prompt=(
                f"Expand the following markdown analysis to at least {min_chars} characters. "
                "Keep structure, increase evidence linkage and depth.\n\n"
                f"{md_output}"
            ),
            temperature=temperature,
            use_system_prompt=True,
            system_prompt="You are a financial novelty and anomaly analyst writing detailed markdown.",
        )
        current_chars = len(md_output or "")

    print("[B] lightweight schema validation...", flush=True)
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
            system_prompt="You are a financial novelty and anomaly analyst.",
            generation_overrides={
                "max_new_tokens": int(os.getenv("PIPELINE_AB_JSON_MAX_NEW_TOKENS", "12000")),
                "do_sample": False,
            },
        )
    except Exception as exc:
        print(f"[B] json conversion failed, using schema fallback: {exc}", flush=True)
        result = client.build_schema_fallback(prompt=to_json_prompt, schema=schema, preview=md_output)
    result["_md_output"] = md_output
    print(
        f"[B] md done in {time.time() - md_t0:.1f}s, validation in {time.time() - json_t0:.1f}s, total={time.time() - t0:.1f}s",
        flush=True,
    )
    return result
