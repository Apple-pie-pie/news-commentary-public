from __future__ import annotations

from copy import deepcopy
import os
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
SECRETS_ENV_PATH = ROOT_DIR / "step0" / "secrets.env"
STEP_DIR = ROOT_DIR / "step"
ARTIFACTS_ROOT = STEP_DIR / "artifacts"
LATEST_ARTIFACTS_DIR = ARTIFACTS_ROOT / "latest"


def parse_env_file(path: Path | None = None) -> dict[str, str]:
    env_path = path or SECRETS_ENV_PATH
    values: dict[str, str] = {}
    if not env_path.exists():
        return values

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if value and len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        values[key] = value
    return values


def apply_env_file(path: Path | None = None, override: bool = False) -> dict[str, str]:
    values = parse_env_file(path)
    for key, value in values.items():
        if override or key not in os.environ or not os.environ.get(key):
            os.environ[key] = value
    return values


def _set_nested(config: dict[str, Any], keys: list[str], value: Any) -> None:
    current = config
    for key in keys[:-1]:
        current = current.setdefault(key, {})
    current[keys[-1]] = value


def apply_step1_secret_overrides(template: dict[str, Any]) -> dict[str, Any]:
    values = parse_env_file()
    config = deepcopy(template)

    # Local-only pipeline: disable COS credentials and buckets.
    _set_nested(config, ["tencent", "secret_id"], "")
    _set_nested(config, ["tencent", "secret_key"], "")
    _set_nested(config, ["cos", "raw_temp_bucket"], "")
    _set_nested(config, ["cos", "permanent_bucket"], "")

    mapping = {
        "SMTP_FROM_EMAIL": ["ses", "sender_email"],
        "SMTP_USER": ["ses", "smtp_username"],
        "SMTP_PASSWORD": ["ses", "smtp_password"],
        "STEP1_GRAPH_ACCOUNT_EMAIL": ["microsoft_graph", "account_email"],
        "STEP1_GRAPH_CLIENT_ID": ["microsoft_graph", "client_id"],
        "STEP1_GRAPH_TENANT_ID": ["microsoft_graph", "tenant_id"],
        "STEP1_ADMIN_USERNAME": ["admin", "username"],
        "STEP1_ADMIN_PASSWORD": ["admin", "password"],
        "STEP1_MODEL_BGE_PATH": ["models", "bge_path"],
        "STEP1_MODEL_RERANKER_PATH": ["models", "reranker_path"],
        "STEP1_MODEL_QWEN_PATH": ["models", "qwen_path"],
        "STEP1_MODEL_SENTIMENT_PATH": ["models", "sentiment_path"],
        "STEP1_OUTLOOK_EMAIL": ["outlook_imap", "email"],
        "STEP1_OUTLOOK_APP_PASSWORD": ["outlook_imap", "app_password"],
        "TUSHARE_TOKEN": ["tushare", "token"],
        "HUGGINGFACE_TOKEN": ["huggingface", "token"],
        "HUGGINGFACE_CACHE_DIR": ["huggingface", "cache_dir"],
    }
    for env_name, keys in mapping.items():
        value = values.get(env_name, "")
        if value != "":
            _set_nested(config, keys, value)

    smtp_host = values.get("SMTP_HOST", "")
    smtp_port = values.get("SMTP_PORT", "")
    if smtp_host:
        _set_nested(config, ["ses", "smtp_host"], smtp_host)
    if smtp_port:
        try:
            _set_nested(config, ["ses", "smtp_port"], int(smtp_port))
        except ValueError:
            _set_nested(config, ["ses", "smtp_port"], smtp_port)

    return config


def build_local_paths() -> dict[str, Path]:
    return {
        "workspace_root": ROOT_DIR,
        "step1_root": ROOT_DIR / "step1",
        "step1_reports": ROOT_DIR / "step1" / "reports",
        "step2_root": ROOT_DIR / "step2",
        "step2_outputs": ROOT_DIR / "step2" / "outputs",
        "step3_root": ROOT_DIR / "step3",
        "step3_outputs": ROOT_DIR / "step3" / "outputs",
        "step4_root": ROOT_DIR / "step4",
        "step5_root": ROOT_DIR / "step5",
        "step5_outputs": ROOT_DIR / "step5" / "outputs",
        "artifacts_root": ARTIFACTS_ROOT,
        "latest_artifacts": LATEST_ARTIFACTS_DIR,
    }
