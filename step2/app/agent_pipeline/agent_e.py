from __future__ import annotations

import os
import time
from pathlib import Path

import requests  # type: ignore[import-not-found]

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


def _split_paragraph_chunks(text: str, max_chars: int) -> list[str]:
    value = (text or "").strip()
    if not value:
        return [""]
    if max_chars <= 0 or len(value) <= max_chars:
        return [value]

    parts = [p for p in value.split("\n\n") if p.strip()]
    chunks: list[str] = []
    buf = ""
    for p in parts:
        candidate = p if not buf else f"{buf}\n\n{p}"
        if len(candidate) > max_chars and buf:
            chunks.append(buf)
            buf = p
        else:
            buf = candidate
    if buf:
        chunks.append(buf)
    return chunks or [value]


def run_agent_e(
    deepseek_api_base: str,
    deepseek_api_key: str,
    model_name: str,
    temperature: float,
    prompt_path: Path,
    draft_article_zh: str,
    original_news_reference_zh: str,
    run_date: str,
) -> str:
    base_prompt = prompt_path.read_text(encoding="utf-8")

    draft_text = (draft_article_zh or "").strip()
    source_text = (original_news_reference_zh or "").strip()

    max_prompt_chars = int(os.getenv("PIPELINE_E_MAX_PROMPT_CHARS", "80000"))
    source_max_chars = int(os.getenv("PIPELINE_E_SOURCE_MAX_CHARS", "40000"))
    chunk_chars = int(os.getenv("PIPELINE_E_CHUNK_CHARS", "2200"))

    lead = (
        f"{base_prompt}\n"
        f"日期: {run_date}\n"
        "原始新闻材料（仅可使用这里的 summary/full_text 作为事实依据）：\n"
    )
    mid = "\n\n待核查文章（仅修正事实错误，不改风格和结构）：\n"
    tail = "\n\n请直接输出修正后的中文终稿全文。"

    if source_max_chars > 0:
        source_text = source_text[:source_max_chars]

    headers = {"Content-Type": "application/json"}
    if deepseek_api_key:
        headers["Authorization"] = f"Bearer {deepseek_api_key}"

    base_max_tokens = int(os.getenv("PIPELINE_E_MAX_TOKENS", "3500"))

    retries_raw = int(os.getenv("PIPELINE_DEEPSEEK_RETRIES", "1000"))
    max_retries = retries_raw if retries_raw > 0 else 1000
    connect_timeout = int(os.getenv("PIPELINE_DEEPSEEK_CONNECT_TIMEOUT", "30"))
    read_timeout = int(os.getenv("PIPELINE_DEEPSEEK_READ_TIMEOUT", "240"))
    retry_sleep_seconds = float(os.getenv("PIPELINE_DEEPSEEK_RETRY_SLEEP_SECONDS", "1"))

    chunk_list = _split_paragraph_chunks(draft_text, chunk_chars)
    fixed_chunks: list[str] = []
    session = requests.Session()
    session.headers.update(headers)

    for idx, chunk in enumerate(chunk_list, start=1):
        chunk_prompt = (
            lead
            + source_text
            + mid
            + chunk
            + tail
            + f"\n\n当前段落: {idx}/{len(chunk_list)}。仅输出该段修订后的正文。"
        )

        if max_prompt_chars > 0 and len(chunk_prompt) > max_prompt_chars:
            # Keep source material as priority; trim chunk only when absolutely needed.
            over = len(chunk_prompt) - max_prompt_chars
            chunk = chunk[:-over] if over < len(chunk) else chunk[: max(0, len(chunk) // 2)]
            chunk_prompt = (
                lead
                + source_text
                + mid
                + chunk
                + tail
                + f"\n\n当前段落: {idx}/{len(chunk_list)}。仅输出该段修订后的正文。"
            )

        payload = {
            "model": model_name,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "你是事实核查编辑。你只能依据给定新闻原文核查事实，"
                        "只允许修正事实错误，禁止改写风格和结构。"
                    ),
                },
                {"role": "user", "content": chunk_prompt},
            ],
            "temperature": temperature,
            "stream": False,
            "max_tokens": base_max_tokens,
        }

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
                payload["max_tokens"] = max(1200, int(base_max_tokens / scale))

                r = session.post(
                    f"{deepseek_api_base.rstrip('/')}/chat/completions",
                    json=payload,
                    timeout=(connect_timeout, read_timeout),
                )
                r.raise_for_status()
                body = r.json()
                message = body.get("choices", [{}])[0].get("message", {})
                text = str(message.get("content", "")).strip()
                if not text:
                    raise ModelCallError("deepseek returned empty final content for Agent E")
                text = text.replace("<think>", "").replace("</think>", "").strip()
                fixed_chunks.append(text)
                break
            except Exception as exc:
                last_error = exc
                attempt += 1
                if attempt >= max_retries:
                    raise ModelCallError(
                        f"deepseek fact-check failed at chunk {idx}/{len(chunk_list)}: {type(last_error).__name__}: {last_error}"
                    )

                sleep_s = max(0.0, retry_sleep_seconds)
                print(
                    f"[AgentE] chunk {idx}/{len(chunk_list)} retry {attempt}/{max_retries} after {type(exc).__name__}: {exc}; sleep={sleep_s:.1f}s",
                    flush=True,
                )
                time.sleep(sleep_s)

    return "\n\n".join([x for x in fixed_chunks if x.strip()]).strip()
