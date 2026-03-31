from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Any

import yaml
from dotenv import load_dotenv


DEFAULT_AGENT_A = "Nanbeige/Nanbeige4.1-3B"
DEFAULT_AGENT_B = "bigscience/bloom-7b1"
DEFAULT_AGENT_C = "tencent/HY-MT1.5-1.8B"
DEFAULT_AGENT_D = "deepseek-reasoner"
DEFAULT_TEMP_A = 0.3
DEFAULT_TEMP_B = 0.6
DEFAULT_TEMP_C = 0.3
DEFAULT_TEMP_D = 0.5
DEFAULT_DEEPSEEK_API_BASE = "https://api.deepseek.com/v1"
DEFAULT_DEEPSEEK_API_KEY = ""


@dataclass
class RuntimeConfig:
    reports_dir: Path
    output_dir: Path
    top_k: int
    extra_k: int
    max_items: int
    min_text_length: int
    timeout_seconds: int
    max_retries: int


@dataclass
class ModelConfig:
    agent_a: str
    agent_b: str
    agent_c: str
    agent_d: str
    temp_a: float
    temp_b: float
    temp_c: float
    temp_d: float
    deepseek_api_base: str
    deepseek_api_key: str


@dataclass
class AppSettings:
    root_dir: Path
    runtime: RuntimeConfig
    models: ModelConfig


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_settings(root_dir: Path) -> AppSettings:
    workspace_root = root_dir.parent
    if str(workspace_root) not in sys.path:
        sys.path.insert(0, str(workspace_root))
    try:
        from step0.shared_config import apply_env_file

        apply_env_file()
    except Exception:
        pass
    load_dotenv(root_dir / ".env")

    runtime_yaml = _read_yaml(root_dir / "configs" / "runtime.yaml")
    models_yaml = _read_yaml(root_dir / "configs" / "models.yaml")
    pipeline_cfg = runtime_yaml.get("pipeline", {})
    models_cfg = models_yaml.get("models", {})

    runtime = RuntimeConfig(
        reports_dir=root_dir / os.getenv("PIPELINE_REPORTS_DIR", pipeline_cfg.get("reports_dir", "reports")),
        output_dir=root_dir / os.getenv("PIPELINE_OUTPUT_DIR", pipeline_cfg.get("output_dir", "outputs")),
        top_k=int(os.getenv("PIPELINE_TOP_K", pipeline_cfg.get("top_k", 12))),
        extra_k=int(os.getenv("PIPELINE_EXTRA_K", pipeline_cfg.get("extra_k", 8))),
        max_items=int(os.getenv("PIPELINE_MAX_ITEMS", pipeline_cfg.get("max_items", 20))),
        min_text_length=int(os.getenv("PIPELINE_MIN_TEXT_LENGTH", pipeline_cfg.get("min_text_length", 200))),
        timeout_seconds=int(os.getenv("TIMEOUT_SECONDS", pipeline_cfg.get("timeout_seconds", 180))),
        max_retries=int(os.getenv("MAX_RETRIES", pipeline_cfg.get("max_retries", 1))),
    )

    model_a_cfg = models_cfg.get("agent_a", {})
    model_b_cfg = models_cfg.get("agent_b", {})
    model_c_cfg = models_cfg.get("agent_c", {})
    model_d_cfg = models_cfg.get("agent_d", {})

    models = ModelConfig(
        agent_a=str(model_a_cfg.get("name", DEFAULT_AGENT_A)),
        agent_b=str(model_b_cfg.get("name", DEFAULT_AGENT_B)),
        agent_c=str(model_c_cfg.get("name", DEFAULT_AGENT_C)),
        agent_d=str(model_d_cfg.get("name", DEFAULT_AGENT_D)),
        temp_a=float(model_a_cfg.get("temperature", DEFAULT_TEMP_A)),
        temp_b=float(model_b_cfg.get("temperature", DEFAULT_TEMP_B)),
        temp_c=float(model_c_cfg.get("temperature", DEFAULT_TEMP_C)),
        temp_d=float(model_d_cfg.get("temperature", DEFAULT_TEMP_D)),
        deepseek_api_base=os.getenv("DEEPSEEK_API_BASE", model_d_cfg.get("api_base", DEFAULT_DEEPSEEK_API_BASE)),
        deepseek_api_key=(
            os.getenv("DEEPSEEK_API_KEY", "").strip()
            or str(model_d_cfg.get("api_key", DEFAULT_DEEPSEEK_API_KEY)).strip()
        ),
    )

    return AppSettings(root_dir=root_dir, runtime=runtime, models=models)
