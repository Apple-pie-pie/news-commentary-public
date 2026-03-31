from __future__ import annotations

import os
import time
import requests
from pathlib import Path

from app.common.exceptions import ModelCallError


def _deepseek_network_precheck(
    *,
    api_base: str,
    headers: dict,
    timeout_seconds: int,
) -> None:
    probe_url = f"{api_base.rstrip('/')}/models"
    r = requests.get(probe_url, headers=headers, timeout=timeout_seconds)
    r.raise_for_status()


def validate_deepseek_connection(deepseek_api_base: str, deepseek_api_key: str) -> None:
    if not (deepseek_api_key or "").strip():
        raise ModelCallError("deepseek preflight failed: missing DEEPSEEK_API_KEY")

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {deepseek_api_key.strip()}",
    }
    try:
        r = requests.get(f"{deepseek_api_base.rstrip('/')}/models", headers=headers, timeout=20)
        r.raise_for_status()
    except Exception as exc:
        raise ModelCallError(f"deepseek preflight failed: {type(exc).__name__}: {exc}") from exc


def run_agent_d(
    deepseek_api_base: str,
    deepseek_api_key: str,
    model_name: str,
    temperature: float,
    prompt_path: Path,
    synthesis_input_zh: str,
    run_date: str,
    style_reference_zh: str = "",
) -> str:
    base_prompt = prompt_path.read_text(encoding="utf-8")
    facts_text = (synthesis_input_zh or "").strip()
    style_text = (style_reference_zh or "").strip()

    fact_weight = int(os.getenv("PIPELINE_D_FACT_WEIGHT", "70"))
    style_weight = int(os.getenv("PIPELINE_D_STYLE_WEIGHT", "30"))
    if fact_weight < 0:
        fact_weight = 0
    if style_weight < 0:
        style_weight = 0
    if fact_weight == 0 and style_weight == 0:
        fact_weight, style_weight = 70, 30

    max_prompt_chars = int(os.getenv("PIPELINE_D_MAX_PROMPT_CHARS", "120000"))
    lead = (
        f"{base_prompt}\n"
        f"日期: {run_date}\n"
        f"写作取向: 事实依据约{fact_weight}%，文风借鉴约{style_weight}%。\n"
    )
    tail = "\n请直接输出最终中文可读文章正文，尽量整段叙述，减少分点。"

    if style_text:
        facts_head = "中文输入材料（事实依据，优先级更高）：\n"
        style_head = "\n\n参考文风样本（仅学习表达风格，不得引入样本中的事实、数据或事件）：\n"
        fixed = lead + facts_head + style_head + tail

        if max_prompt_chars > 0:
            remain = max(0, max_prompt_chars - len(fixed))
            total_w = max(1, fact_weight + style_weight)
            facts_budget = int(remain * (fact_weight / total_w))
            style_budget = remain - facts_budget

            trimmed_facts = facts_text[:facts_budget]
            trimmed_style = style_text[:style_budget]
        else:
            trimmed_facts = facts_text
            trimmed_style = style_text

        prompt = lead + facts_head + trimmed_facts + style_head + trimmed_style + tail
    else:
        facts_head = "中文输入材料：\n"
        fixed = lead + facts_head + tail
        if max_prompt_chars > 0:
            remain = max(0, max_prompt_chars - len(fixed))
            trimmed_facts = facts_text[:remain]
        else:
            trimmed_facts = facts_text
        prompt = lead + facts_head + trimmed_facts + tail

    headers = {"Content-Type": "application/json"}
    if deepseek_api_key:
        headers["Authorization"] = f"Bearer {deepseek_api_key}"

    base_max_tokens = int(os.getenv("PIPELINE_D_MAX_TOKENS", "6000"))
    payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": "你是专业财经记者，请深度思考后写作，输出完整连贯的中文长文，少用分点。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": temperature,
        "stream": False,
        "max_tokens": base_max_tokens,
    }

    retries_raw = int(os.getenv("PIPELINE_DEEPSEEK_RETRIES", "1000"))
    max_retries = retries_raw if retries_raw > 0 else 1000
    connect_timeout = int(os.getenv("PIPELINE_DEEPSEEK_CONNECT_TIMEOUT", "30"))
    read_timeout = int(os.getenv("PIPELINE_DEEPSEEK_READ_TIMEOUT", "240"))
    retry_sleep_seconds = float(os.getenv("PIPELINE_DEEPSEEK_RETRY_SLEEP_SECONDS", "1"))
    last_error: Exception | None = None
    attempt = 0
    while True:
        try:
            if os.getenv("PIPELINE_DEEPSEEK_NETWORK_CHECK", "1") == "1":
                precheck_timeout = int(os.getenv("PIPELINE_DEEPSEEK_NETWORK_CHECK_TIMEOUT", "8"))
                _deepseek_network_precheck(
                    api_base=deepseek_api_base,
                    headers=headers,
                    timeout_seconds=precheck_timeout,
                )

            scale = 2 ** (attempt // 2)
            payload["max_tokens"] = max(1800, int(base_max_tokens / scale))

            r = requests.post(
                f"{deepseek_api_base.rstrip('/')}/chat/completions",
                headers=headers,
                json=payload,
                timeout=(connect_timeout, read_timeout),
            )
            r.raise_for_status()
            body = r.json()
            message = body.get("choices", [{}])[0].get("message", {})
            text = str(message.get("content", "")).strip()
            if not text:
                raise ModelCallError("deepseek returned empty final content")
            return text.replace("<think>", "").replace("</think>", "").strip()
        except Exception as exc:
            last_error = exc
            attempt += 1
            if attempt >= max_retries:
                break

            sleep_s = max(0.0, retry_sleep_seconds)
            print(
                f"[AgentD] deepseek retry {attempt}/{max_retries} after {type(exc).__name__}: {exc}; sleep={sleep_s:.1f}s",
                flush=True,
            )
            time.sleep(sleep_s)

    raise ModelCallError(f"deepseek chat failed: {type(last_error).__name__}: {last_error}")
