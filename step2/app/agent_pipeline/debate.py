from __future__ import annotations

import json
import os
import re
from pathlib import Path

from app.agent_pipeline.hf_client import HFClient


def _as_md_json(title: str, payload: dict) -> str:
    return f"## {title}\n```json\n{json.dumps(payload, ensure_ascii=False, indent=2)}\n```"


def _strip_runtime_fields(value):
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if str(k).startswith("_"):
                continue
            out[k] = _strip_runtime_fields(v)
        return out
    if isinstance(value, list):
        return [_strip_runtime_fields(x) for x in value]
    return value


def _compact_payload(value, *, str_limit: int = 500, list_limit: int = 20):
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            out[k] = _compact_payload(v, str_limit=str_limit, list_limit=list_limit)
        return out
    if isinstance(value, list):
        compacted = [_compact_payload(x, str_limit=str_limit, list_limit=list_limit) for x in value[:list_limit]]
        if len(value) > list_limit:
            compacted.append(f"...({len(value)-list_limit} more items omitted)")
        return compacted
    if isinstance(value, str):
        s = value.strip()
        if len(s) > str_limit:
            return s[:str_limit] + " ...[truncated]"
        return s
    return value


def _clip_text(text: str, max_chars: int) -> str:
    value = (text or "").strip()
    if len(value) <= max_chars:
        return value
    return value[:max_chars] + "\n\n...[truncated]"


def _ensure_min_chars(
    *,
    client: HFClient,
    model_name: str,
    temperature: float,
    use_system_prompt: bool,
    system_prompt: str,
    schema: dict,
    result: dict,
    min_chars: int,
    retries: int,
) -> dict:
    if min_chars <= 0:
        return result

    current = len(json.dumps(result, ensure_ascii=False))
    for i in range(retries):
        if current >= min_chars:
            break
        expand_prompt = (
            "Expand the following JSON while strictly preserving schema keys and value types. "
            f"Target total JSON length >= {min_chars} characters. "
            "Increase depth, evidence linkage, and reasoning detail; do not add unrelated fields.\n\n"
            f"{json.dumps(result, ensure_ascii=False, indent=2)}"
        )
        result = client.chat_json(
            model=model_name,
            prompt=expand_prompt,
            schema=schema,
            temperature=temperature,
            use_system_prompt=use_system_prompt,
            system_prompt=system_prompt,
            generation_overrides={
                "max_new_tokens": int(os.getenv("PIPELINE_DISCUSS_JSON_MAX_NEW_TOKENS", "12000")),
                "do_sample": False,
            },
        )
        current = len(json.dumps(result, ensure_ascii=False))
        print(f"[DISCUSS] expand {i+1}/{retries} size={current}", flush=True)
    return result


def _extract_section(md_text: str, heading: str) -> list[str]:
    pattern = rf"(?is)^\s*#+\s*{re.escape(heading)}\s*$([\s\S]*?)(?=^\s*#+\s*|\Z)"
    m = re.search(pattern, md_text or "", flags=re.MULTILINE)
    if not m:
        return []
    body = m.group(1)
    items: list[str] = []
    for line in body.splitlines():
        s = line.strip()
        if not s:
            continue
        s = re.sub(r"^[-*\d\.\)\s]+", "", s).strip()
        if s:
            items.append(s)
    return items


def _parse_critique_markdown(md_text: str) -> dict:
    missing = _extract_section(md_text, "Missing Points")
    weak = _extract_section(md_text, "Weak Evidence")
    over = _extract_section(md_text, "Over Claims")

    # Fallback: line-based split when headings are not followed.
    if not (missing or weak or over):
        lines = [x.strip() for x in (md_text or "").splitlines() if x.strip()]
        missing = [x for x in lines if "missing" in x.lower()][:20]
        weak = [x for x in lines if "weak" in x.lower() or "evidence" in x.lower()][:20]
        over = [x for x in lines if "over" in x.lower() or "claim" in x.lower()][:20]

    if not missing:
        missing = ["Missing explicit theme-by-theme evidence linkage"]
    if not weak:
        weak = ["Several conclusions lack direct anchor citations"]
    if not over:
        over = ["Some implications appear stronger than provided evidence"]

    return {
        "missing_points": missing,
        "weak_evidence": weak,
        "over_claims": over,
    }


def run_cross_critique(
    client: HFClient,
    model_name: str,
    temperature: float,
    report_id: str,
    self_role_prompt: str,
    target_output: dict,
    critique_schema_path: Path,
    use_system_prompt: bool,
) -> dict:
    _ = client.load_schema(critique_schema_path)
    compact_target = _compact_payload(_strip_runtime_fields(target_output), str_limit=600, list_limit=24)
    target_md = _as_md_json("Target Output", compact_target)
    md_prompt = (
        f"{self_role_prompt}\n"
        f"Report ID: {report_id}\n"
        f"{target_md}\n"
        "Output markdown critique with sections: Missing Points, Weak Evidence, Over Claims."
    )
    md_output = client.chat_text(
        model=model_name,
        prompt=md_prompt,
        temperature=temperature,
        use_system_prompt=use_system_prompt,
        system_prompt="You are performing strict critique in markdown.",
    )

    min_chars = max(5000, int(os.getenv("PIPELINE_CRITIQUE_MIN_OUTPUT_CHARS", "5000")))
    retries = int(os.getenv("PIPELINE_DISCUSS_EXPAND_RETRIES", "2"))
    current = len(md_output or "")
    for i in range(retries):
        if current >= min_chars:
            break
        prev = md_output
        md_output = client.chat_text(
            model=model_name,
            prompt=(
                f"Expand the following critique markdown to at least {min_chars} characters, "
                "without repeating boilerplate. Keep the same section headings.\n\n"
                f"{md_output}"
            ),
            temperature=temperature,
            use_system_prompt=use_system_prompt,
            system_prompt="You are performing strict critique in markdown.",
        )
        if len(md_output or "") < int(current * 0.8):
            md_output = prev
            print(f"[DISCUSS] critique md expand {i+1}/{retries} rejected due to degeneration", flush=True)
            break
        current = len(md_output or "")
        print(f"[DISCUSS] critique md expand {i+1}/{retries} size={current}", flush=True)

    result = _parse_critique_markdown(md_output)
    result["_md_output"] = md_output
    return result


def run_revised_analysis(
    client: HFClient,
    model_name: str,
    temperature: float,
    report_id: str,
    analysis_input_text: str,
    own_latest_output: dict,
    peer_latest_output: dict,
    own_received_critique: dict,
    own_critique_to_peer: dict,
    revise_prompt: str,
    analysis_schema_path: Path,
    use_system_prompt: bool,
    round_index: int,
) -> dict:
    schema = client.load_schema(analysis_schema_path)
    max_input_chars = int(os.getenv("PIPELINE_DISCUSS_PROMPT_MAX_INPUT_CHARS", "12000"))
    compact_own = _compact_payload(_strip_runtime_fields(own_latest_output), str_limit=500, list_limit=18)
    compact_peer = _compact_payload(_strip_runtime_fields(peer_latest_output), str_limit=500, list_limit=18)
    compact_recv = _compact_payload(_strip_runtime_fields(own_received_critique), str_limit=350, list_limit=24)
    compact_sent = _compact_payload(_strip_runtime_fields(own_critique_to_peer), str_limit=350, list_limit=24)

    own_md = _as_md_json("Your Current Version", compact_own)
    peer_md = _as_md_json("Peer Current Version", compact_peer)
    recv_md = _as_md_json("Critique Received", compact_recv)
    sent_md = _as_md_json("Critique Sent", compact_sent)
    md_prompt = (
        f"{revise_prompt}\n"
        f"Round: {round_index}\n"
        f"Report ID: {report_id}\n"
        f"Original News Input (excerpt):\n{_clip_text(analysis_input_text, max_input_chars)}\n"
        f"{own_md}\n"
        f"{peer_md}\n"
        f"{recv_md}\n"
        f"{sent_md}\n"
        "If the input contains multiple major themes, expand each theme explicitly rather than only a few.\n"
        "For each theme, provide evidence anchors, logic mechanism, and impact chain.\n"
        "Based on all information above, output your new full markdown analysis."
    )

    md_output = client.chat_text(
        model=model_name,
        prompt=md_prompt,
        temperature=temperature,
        use_system_prompt=use_system_prompt,
        system_prompt="You are revising to a stronger full analysis version in markdown.",
    )

    to_json_prompt = (
        "Convert the following markdown analysis into strict JSON matching the schema.\n\n"
        f"{md_output}"
    )
    try:
        result = client.chat_json(
            model=model_name,
            prompt=to_json_prompt,
            schema=schema,
            temperature=temperature,
            use_system_prompt=use_system_prompt,
            system_prompt="You are revising to a stronger full analysis version.",
        )
    except Exception as exc:
        print(f"[DISCUSS] revision json parse failed, using schema fallback: {exc}", flush=True)
        result = client.build_schema_fallback(prompt=to_json_prompt, schema=schema, preview=md_output)
    a_like = {"is_hot_topic", "hot_score", "market_implications"}.issubset(set(schema.get("required", [])))
    if a_like:
        min_chars = max(5000, int(os.getenv("PIPELINE_A_REVISE_MIN_OUTPUT_CHARS", "8000")))
    else:
        min_chars = max(5000, int(os.getenv("PIPELINE_B_REVISE_MIN_OUTPUT_CHARS", "8000")))
    retries = int(os.getenv("PIPELINE_DISCUSS_EXPAND_RETRIES", "2"))
    try:
        result = _ensure_min_chars(
            client=client,
            model_name=model_name,
            temperature=temperature,
            use_system_prompt=use_system_prompt,
            system_prompt="You are revising to a stronger full analysis version.",
            schema=schema,
            result=result,
            min_chars=min_chars,
            retries=retries,
        )
    except Exception as exc:
        print(f"[DISCUSS] revision expand failed, keep current structured result: {exc}", flush=True)
    result["_md_output"] = md_output
    return result
