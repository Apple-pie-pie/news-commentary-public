from __future__ import annotations

import os
from pathlib import Path


def configure_hf_environment(secrets: dict) -> dict:
    """Configure Hugging Face runtime env from secrets config.

    Reads:
      secrets.huggingface.token
      secrets.huggingface.enable_hf_transfer
      secrets.huggingface.cache_dir
      secrets.huggingface.offline
    """
    hf_cfg = secrets.get("huggingface", {})
    token = str(hf_cfg.get("token", "") or "").strip()
    cache_dir = str(hf_cfg.get("cache_dir", "") or "").strip() or "/root/.cache/huggingface"
    enable_transfer = bool(hf_cfg.get("enable_hf_transfer", True))
    offline = bool(hf_cfg.get("offline", True))

    configured = {
        "token_set": False,
        "cache_dir": "",
        "hf_transfer": False,
    }

    if token and token != "REPLACE_ME":
        os.environ["HF_TOKEN"] = token
        os.environ["HUGGINGFACE_HUB_TOKEN"] = token
        configured["token_set"] = True

    if cache_dir:
        Path(cache_dir).mkdir(parents=True, exist_ok=True)
        os.environ["HF_HOME"] = cache_dir
        configured["cache_dir"] = cache_dir

    if enable_transfer:
        os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1"
        configured["hf_transfer"] = True

    if offline:
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        os.environ["HF_HUB_OFFLINE"] = "1"

    return configured
