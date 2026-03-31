from __future__ import annotations

import gc
import json
import os
import re
from pathlib import Path
from typing import Any

import torch
from huggingface_hub import snapshot_download
from jsonschema import validate
from transformers import AutoModelForCausalLM, AutoTokenizer
import yaml

from app.common.exceptions import ModelCallError


class HFClient:
    MODELS_ROOT = Path("/root/models/hf")

    def __init__(self, timeout_seconds: int, max_retries: int) -> None:
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._loaded_model_name: str | None = None
        self._tokenizer = None
        self._model = None

    @staticmethod
    def _model_dir_name(model_id: str) -> str:
        return model_id.replace("/", "__")

    @staticmethod
    def _trace_enabled() -> bool:
        return os.getenv("PIPELINE_TRACE_IO", "0") == "1"

    @staticmethod
    def _trace(stage: str, text: str = "") -> None:
        if not HFClient._trace_enabled():
            return
        value = (text or "").replace("\n", "\\n")
        preview = value[:200]
        print(f"[TRACE] {stage} len={len(text or '')} preview={preview}", flush=True)

    def download_model(self, model_id: str) -> Path:
        # 1) If model_id itself is a local path, use it directly.
        direct_path = Path(model_id)
        if direct_path.exists() and direct_path.is_dir():
            return direct_path

        self.MODELS_ROOT.mkdir(parents=True, exist_ok=True)
        local_dir = self.MODELS_ROOT / self._model_dir_name(model_id)

        force_refresh = os.getenv("FORCE_REFRESH_MODELS", "0") == "1"
        if not force_refresh and local_dir.exists():
            has_config = (local_dir / "config.json").exists()
            has_weights = any(local_dir.glob("*.safetensors")) or any(local_dir.glob("*.bin"))
            if has_config and has_weights:
                return local_dir

        # 2) Optional strict offline mode: do not attempt network download.
        strict_offline = os.getenv("PIPELINE_DISABLE_HF_DOWNLOAD", "0") == "1"
        if strict_offline:
            raise ModelCallError(
                f"local model not ready and download disabled: model={model_id}, expected_dir={local_dir}"
            )

        snapshot_download(
            repo_id=model_id,
            local_dir=str(local_dir),
            local_dir_use_symlinks=False,
            resume_download=True,
            local_files_only=os.getenv("HF_HUB_OFFLINE", "0") == "1",
        )
        return local_dir

    def _unload_current_model(self) -> None:
        self._model = None
        self._tokenizer = None
        self._loaded_model_name = None
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    def release_memory(self) -> None:
        self._unload_current_model()

    def _ensure_model(self, model_id: str) -> tuple[Any, Any]:
        if self._loaded_model_name == model_id and self._model is not None and self._tokenizer is not None:
            return self._tokenizer, self._model

        self._unload_current_model()
        local_dir = self.download_model(model_id)

        try:
            tokenizer = AutoTokenizer.from_pretrained(str(local_dir), trust_remote_code=True)
        except Exception as exc_fast:
            # Fast tokenizer files may be corrupted or incompatible; fall back to slow tokenizer.
            try:
                tokenizer = AutoTokenizer.from_pretrained(
                    str(local_dir),
                    trust_remote_code=True,
                    use_fast=False,
                )
            except Exception as exc_slow:
                raise ModelCallError(
                    f"tokenizer load failed for {model_id}: fast={exc_fast}; slow={exc_slow}. "
                    "Try deleting local model cache and re-downloading."
                ) from exc_slow

        model = AutoModelForCausalLM.from_pretrained(
            str(local_dir),
            trust_remote_code=True,
            torch_dtype="auto",
            device_map="auto",
        )

        self._loaded_model_name = model_id
        self._tokenizer = tokenizer
        self._model = model
        return tokenizer, model

    @staticmethod
    def _build_messages(prompt: str, use_system_prompt: bool, system_prompt: str) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = []
        if use_system_prompt and system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        return messages

    @staticmethod
    def _strip_assistant_prefix(text: str) -> str:
        value = (text or "").strip()
        if value.lower().startswith("assistant:"):
            return value.split(":", 1)[1].strip()
        return value

    @staticmethod
    def _sanitize_json_like_text(raw: str) -> str:
        # Common corruption from markdown-style escaping in model outputs.
        text = (raw or "").replace("\\_", "_")
        # Drop invalid backslash escapes while preserving valid JSON escapes.
        text = re.sub(r"\\(?![\"\\/bfnrtu])", "", text)
        return text

    @staticmethod
    def _extract_json_object(content: str) -> dict[str, Any]:
        raw = (content or "").strip()
        if not raw:
            raise ValueError("empty response content")

        # Drop explicit reasoning blocks if a model emits them.
        raw = re.sub(r"<think>[\s\S]*?</think>", "", raw, flags=re.IGNORECASE).strip()
        if raw.startswith("```"):
            raw = raw.strip("`").strip()
            if raw.lower().startswith("json"):
                raw = raw[4:].strip()
        raw = HFClient._sanitize_json_like_text(raw)
        try:
            return json.loads(raw)
        except Exception:
            start = raw.find("{")
            end = raw.rfind("}")
            if start >= 0 and end > start:
                candidate = HFClient._sanitize_json_like_text(raw[start : end + 1])
                try:
                    return json.loads(candidate)
                except Exception:
                    # YAML parser is more tolerant for near-JSON outputs.
                    parsed = yaml.safe_load(candidate)
                    if isinstance(parsed, dict):
                        return parsed
                    raise ValueError("parsed content is not a JSON object")
            raise

    @staticmethod
    def load_schema(path: Path) -> dict[str, Any]:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)

    @staticmethod
    def _resolve_max_new_tokens(tokenizer: Any, input_len: int, requested: int) -> int:
        # Transformers may use extremely large sentinels for "unbounded" model_max_length.
        raw_max = getattr(tokenizer, "model_max_length", None)
        model_max = None
        if isinstance(raw_max, int) and 0 < raw_max < 1_000_000:
            model_max = raw_max

        if model_max is not None:
            # Keep at least a small generation budget if input is near max length.
            available = max(model_max - input_len - 8, 64)
            return max(64, min(requested, available))

        # If model window is unknown, still cap to a practical upper bound.
        return max(64, min(requested, 131072))

    @staticmethod
    def _to_str_list(value: Any) -> list[str]:
        if isinstance(value, list):
            return [str(x) for x in value if str(x).strip()]
        if isinstance(value, dict):
            rows: list[str] = []
            for k, v in value.items():
                if isinstance(v, list):
                    rows.append(f"{k}: " + "；".join([str(x) for x in v]))
                else:
                    rows.append(f"{k}: {v}")
            return [x for x in rows if x.strip()]
        if value is None:
            return []
        text = str(value).strip()
        return [text] if text else []

    @staticmethod
    def _sanitize_generation_kwargs(kwargs: dict[str, Any]) -> dict[str, Any]:
        out = dict(kwargs)
        if not out.get("do_sample", False):
            out.pop("temperature", None)
            out.pop("top_p", None)
            out.pop("top_k", None)
        return out

    def _coerce_to_schema(self, data: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
        required = set(schema.get("required", []))
        if not required:
            return data

        # hot_analysis.schema.json: strict whitelist mapping only.
        if {"is_hot_topic", "hot_score", "market_implications"}.issubset(required):
            out = dict(data)
            out["article_id"] = str(out.get("article_id") or out.get("event_id") or "")
            out["is_hot_topic"] = bool(out.get("is_hot_topic", out.get("is_truly_hot", True)))
            out["hot_score"] = float(out.get("hot_score", 70 if out["is_hot_topic"] else 40))
            out["core_judgment"] = str(out.get("core_judgment") or out.get("event_description") or "")
            out["why_hot"] = self._to_str_list(out.get("why_hot") or out.get("evidence_anchors"))

            impact_source = out.get("impact_chain")
            out["impact_chain"] = self._to_str_list(impact_source)

            short_term = out.get("market_implications", {}).get("short_term") if isinstance(out.get("market_implications"), dict) else None
            mid_term = out.get("market_implications", {}).get("mid_term") if isinstance(out.get("market_implications"), dict) else None
            long_term = out.get("market_implications", {}).get("long_term") if isinstance(out.get("market_implications"), dict) else None
            if not short_term:
                short_term = "；".join(self._to_str_list(out.get("short_term_implications")))
            if not mid_term:
                mid_term = "；".join(self._to_str_list(out.get("mid_term_implications")))
            if not long_term:
                long_term = "；".join(self._to_str_list(out.get("long_term_implications")))
            out["market_implications"] = {
                "short_term": str(short_term or ""),
                "mid_term": str(mid_term or ""),
                "long_term": str(long_term or ""),
            }

            out["counter_risks"] = self._to_str_list(out.get("counter_risks"))
            out["confidence"] = float(out.get("confidence", 60))
            return out

        # novelty_analysis.schema.json: strict whitelist mapping only.
        if {"novelty_score", "anomaly_score", "innovation_score"}.issubset(required):
            out = dict(data)
            base_score = float(out.get("novelty_score", out.get("hot_score", 70)))
            out["article_id"] = str(out.get("article_id") or out.get("event_id") or "")
            out["novelty_score"] = float(out.get("novelty_score", base_score))
            out["anomaly_score"] = float(out.get("anomaly_score", base_score))
            out["innovation_score"] = float(out.get("innovation_score", max(0, base_score - 5)))
            out["core_novelty"] = str(out.get("core_novelty") or out.get("core_judgment") or out.get("event_description") or "")
            out["what_is_unusual"] = self._to_str_list(out.get("what_is_unusual") or out.get("evidence_anchors") or out.get("why_hot"))
            out["broken_prior_beliefs"] = self._to_str_list(out.get("broken_prior_beliefs") or out.get("invalidation_conditions"))
            out["historical_comparison"] = str(out.get("historical_comparison") or "；".join(self._to_str_list(out.get("mid_term_implications"))))
            out["false_alarm_risks"] = self._to_str_list(out.get("false_alarm_risks") or out.get("counter_risks"))
            out["confidence"] = float(out.get("confidence", 70))
            return out

        # critique.schema.json: id is optional at report level, three arrays are required.
        if {"missing_points", "weak_evidence", "over_claims"}.issubset(required):
            out = dict(data)
            out["missing_points"] = self._to_str_list(out.get("missing_points"))
            out["weak_evidence"] = self._to_str_list(out.get("weak_evidence"))
            out["over_claims"] = self._to_str_list(out.get("over_claims"))
            return out

        return data

    def _build_schema_fallback(self, prompt: str, schema: dict[str, Any], preview: str) -> dict[str, Any]:
        required = set(schema.get("required", []))
        article_match = re.search(r"(?:Article|Report) ID:\s*([A-Za-z0-9_-]+)", prompt or "")
        article_id = article_match.group(1) if article_match else "UNKNOWN_ARTICLE"
        snippet = (preview or "").strip()[:240]

        if {"is_hot_topic", "hot_score", "market_implications"}.issubset(required):
            return {
                "article_id": article_id,
                "is_hot_topic": True,
                "hot_score": 65.0,
                "core_judgment": snippet or "Market-sensitive event requires follow-up verification.",
                "why_hot": ["Cross-market sensitivity detected", "Potential macro and supply-chain implications"],
                "impact_chain": [
                    "Geopolitical and policy signal shift",
                    "Risk premium repricing",
                    "Asset and sector volatility",
                ],
                "market_implications": {
                    "short_term": "Volatility likely elevated; monitor risk transmission.",
                    "mid_term": "Policy and supply responses may drive divergence.",
                    "long_term": "Persistent uncertainty may reshape allocation preferences.",
                },
                "counter_risks": ["Rapid de-escalation", "Policy stabilization", "Supply recovery"],
                "confidence": 50.0,
            }

        if {"novelty_score", "anomaly_score", "innovation_score"}.issubset(required):
            return {
                "article_id": article_id,
                "novelty_score": 60.0,
                "anomaly_score": 58.0,
                "innovation_score": 55.0,
                "core_novelty": snippet or "Unusual co-movement across multiple macro and market signals.",
                "what_is_unusual": ["Signal concentration", "Cross-asset coupling"],
                "broken_prior_beliefs": ["Linear pass-through assumption", "Stable corridor assumption"],
                "historical_comparison": "Comparable to prior regional shocks with faster sentiment transmission.",
                "false_alarm_risks": ["Headline noise", "Temporary repricing"],
                "confidence": 50.0,
            }

        if {"missing_points", "weak_evidence", "over_claims"}.issubset(required):
            return {
                "missing_points": ["Need clearer evidence linkage"],
                "weak_evidence": ["Some claims lack direct citation anchors"],
                "over_claims": ["Potential overgeneralization in impact narrative"],
            }

        return {"article_id": article_id}

    def build_schema_fallback(self, prompt: str, schema: dict[str, Any], preview: str = "") -> dict[str, Any]:
        fallback = self._build_schema_fallback(prompt=prompt, schema=schema, preview=preview)
        fallback = self._coerce_to_schema(fallback, schema)
        validate(instance=fallback, schema=schema)
        return fallback

    def chat_json(
        self,
        model: str,
        prompt: str,
        schema: dict[str, Any],
        temperature: float,
        use_system_prompt: bool = True,
        system_prompt: str = "",
        generation_overrides: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        last_error: Exception | None = None
        last_raw_preview = ""
        self._trace("chat_json.prompt", prompt)
        for _ in range(self.max_retries + 1):
            content = ""
            try:
                format_prompt = (
                    f"{prompt}\n\n"
                    "Return one valid JSON object only."
                )
                content = self.chat_text(
                    model=model,
                    prompt=format_prompt,
                    temperature=temperature,
                    use_system_prompt=use_system_prompt,
                    system_prompt=system_prompt,
                    generation_overrides=generation_overrides,
                )

                if "{" not in (content or ""):
                    # Secondary pass for instruction-echo outputs.
                    schema_keys = ", ".join(list(schema.get("properties", {}).keys()))
                    alt_prompt = (
                        f"{prompt}\n\n"
                        "Output JSON only. Start with '{' and end with '}'.\n"
                        f"Top-level keys: {schema_keys}."
                    )
                    content = self.chat_text(
                        model=model,
                        prompt=alt_prompt,
                        temperature=0.0,
                        use_system_prompt=False,
                        generation_overrides=generation_overrides,
                    )

                self._trace("chat_json.raw", content)
                last_raw_preview = (content or "").strip()[:500]
                parsed = self._extract_json_object(content)
                try:
                    validate(instance=parsed, schema=schema)
                except Exception:
                    parsed = self._coerce_to_schema(parsed, schema)
                    validate(instance=parsed, schema=schema)
                return parsed
            except Exception as exc:
                last_error = exc
                # Repair pass: only attempt when there is actual text to repair.
                if not (content or "").strip():
                    continue
                if "{" not in content:
                    # The model is likely echoing instructions instead of JSON.
                    continue
                try:
                    repair_prompt = (
                        "Convert the following text to strict JSON only. "
                        "Do not include markdown fences or any explanation.\n\n"
                        "Do not output any <think> tags, comments, or analysis.\n\n"
                        f"{content}"
                    )
                    repaired = self.chat_text(
                        model=model,
                        prompt=repair_prompt,
                        temperature=0.0,
                        use_system_prompt=False,
                        generation_overrides=generation_overrides,
                    )
                    repaired_text = repaired.strip()
                    if (
                        repaired_text.startswith("Do not output any <think>")
                        or repaired_text.startswith("Use normal")
                        or "{" not in repaired_text
                    ):
                        raise ValueError("repair response echoed instructions instead of JSON")
                    self._trace("chat_json.repaired", repaired)
                    last_raw_preview = (repaired or "").strip()[:500]
                    parsed = self._extract_json_object(repaired)
                    try:
                        validate(instance=parsed, schema=schema)
                    except Exception:
                        parsed = self._coerce_to_schema(parsed, schema)
                        validate(instance=parsed, schema=schema)
                    return parsed
                except Exception as repair_exc:
                    last_error = repair_exc

        preview = f" | preview={last_raw_preview!r}" if last_raw_preview else ""
        allow_fallback = os.getenv("PIPELINE_ALLOW_SCHEMA_FALLBACK", "0") == "1"
        if allow_fallback:
            try:
                fallback = self._build_schema_fallback(prompt=prompt, schema=schema, preview=last_raw_preview)
                fallback = self._coerce_to_schema(fallback, schema)
                validate(instance=fallback, schema=schema)
                return fallback
            except Exception:
                pass
        raise ModelCallError(f"hf chat_json failed: {last_error}{preview}")

    def chat_text(
        self,
        model: str,
        prompt: str,
        temperature: float,
        use_system_prompt: bool = True,
        system_prompt: str = "",
        generation_overrides: dict[str, Any] | None = None,
    ) -> str:
        tokenizer, hf_model = self._ensure_model(model)
        messages = self._build_messages(prompt, use_system_prompt, system_prompt)
        self._trace("chat_text.prompt", prompt)

        last_error: Exception | None = None
        for _ in range(self.max_retries + 1):
            try:
                candidates: list[Any] = []
                is_nanbeige = "Nanbeige/Nanbeige4.1-3B" in model
                is_mistral = "mistralai/Mistral-7B-Instruct-v0.2" in model

                # Nanbeige official formatting path (HF model card):
                # apply_chat_template(tokenize=False, add_generation_prompt=True)
                # then tokenizer(..., add_special_tokens=False)
                if is_nanbeige and hasattr(tokenizer, "apply_chat_template"):
                    try:
                        prompt_text = tokenizer.apply_chat_template(
                            messages,
                            tokenize=False,
                            add_generation_prompt=True,
                        )
                        candidates.append(tokenizer(prompt_text, add_special_tokens=False, return_tensors="pt"))
                    except Exception:
                        pass

                # Mistral v0.2 prefers standard chat-template path with generation prompt.
                if is_mistral and hasattr(tokenizer, "apply_chat_template"):
                    try:
                        candidates.append(
                            tokenizer.apply_chat_template(
                                messages,
                                tokenize=True,
                                add_generation_prompt=True,
                                return_tensors="pt",
                            )
                        )
                    except Exception:
                        pass

                if hasattr(tokenizer, "apply_chat_template"):
                    # Some model templates are strict about generation prompt flags.
                    try:
                        candidates.append(
                            tokenizer.apply_chat_template(
                                messages,
                                tokenize=True,
                                add_generation_prompt=True,
                                return_tensors="pt",
                                return_dict=False,
                            )
                        )
                    except Exception:
                        try:
                            candidates.append(
                                tokenizer.apply_chat_template(
                                    messages,
                                    tokenize=True,
                                    add_generation_prompt=False,
                                    return_tensors="pt",
                                    return_dict=False,
                                )
                            )
                        except Exception:
                            pass

                # Always keep a plain-text tokenization fallback.
                plain = "\n".join([m["content"] for m in messages])
                encoded = tokenizer(plain, return_tensors="pt")
                candidates.append(encoded)

                try:
                    model_device = next(hf_model.parameters()).device
                except Exception:
                    model_device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

                pad_token_id = tokenizer.pad_token_id or tokenizer.eos_token_id

                content = ""
                for candidate in candidates:
                    input_ids = candidate
                    attention_mask = None
                    if hasattr(input_ids, "input_ids"):
                        attention_mask = getattr(input_ids, "attention_mask", None)
                        input_ids = input_ids.input_ids
                    if isinstance(input_ids, dict):
                        attention_mask = input_ids.get("attention_mask")
                        input_ids = input_ids.get("input_ids")
                    if isinstance(input_ids, list):
                        input_ids = torch.tensor([input_ids], dtype=torch.long)
                    if not isinstance(input_ids, torch.Tensor):
                        continue

                    input_ids = input_ids.to(model_device)
                    if isinstance(attention_mask, torch.Tensor):
                        attention_mask = attention_mask.to(model_device)
                    else:
                        attention_mask = torch.ones_like(input_ids, device=model_device)

                    env_max_new_tokens = int(os.getenv("PIPELINE_MAX_NEW_TOKENS", "1024"))
                    requested_max_new_tokens = max(64, env_max_new_tokens)
                    effective_max_new_tokens = self._resolve_max_new_tokens(
                        tokenizer=tokenizer,
                        input_len=int(input_ids.shape[-1]),
                        requested=requested_max_new_tokens,
                    )

                    first_pass = {
                        "max_new_tokens": effective_max_new_tokens,
                        "do_sample": temperature > 0,
                        "temperature": max(temperature, 1e-5),
                        "top_p": 0.9,
                        "pad_token_id": pad_token_id,
                    }
                    if is_nanbeige:
                        first_pass.update({
                            "temperature": 0.6,
                            "top_p": 0.95,
                            "repetition_penalty": 1.0,
                            "eos_token_id": 166101,
                        })
                    if is_mistral:
                        # Favor deterministic decoding for stable structured output.
                        first_pass.update({
                            "do_sample": False,
                            "repetition_penalty": 1.0,
                            "eos_token_id": tokenizer.eos_token_id,
                        })
                    if generation_overrides:
                        first_pass.update(generation_overrides)

                    passes = [
                        first_pass,
                        {
                            "max_new_tokens": first_pass.get("max_new_tokens", 1024),
                            "do_sample": False,
                            "pad_token_id": pad_token_id,
                        },
                    ]

                    for gen_kwargs in passes:
                        safe_kwargs = self._sanitize_generation_kwargs(gen_kwargs)
                        output = hf_model.generate(input_ids=input_ids, attention_mask=attention_mask, **safe_kwargs)
                        generated = output[0][input_ids.shape[-1] :]
                        content = tokenizer.decode(generated, skip_special_tokens=True).strip()
                        content = self._strip_assistant_prefix(content)
                        if not content:
                            decoded_full = tokenizer.decode(output[0], skip_special_tokens=True).strip()
                            if decoded_full.startswith(plain):
                                content = decoded_full[len(plain) :].strip()
                        if content:
                            break
                    if content:
                        break

                if not content:
                    raise ModelCallError("hf chat_text returned empty content after sampled+deterministic retries")
                self._trace("chat_text.output", content)
                return content
            except Exception as exc:
                last_error = exc

        err = f"{type(last_error).__name__}: {last_error!r}" if last_error is not None else "unknown"
        raise ModelCallError(f"hf chat_text failed: {err}")
