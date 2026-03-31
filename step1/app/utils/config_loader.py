from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml


def load_yaml(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Missing config file: {path}")
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


class ConfigLoader:
    @staticmethod
    def load_yaml(path: str | Path) -> dict[str, Any]:
        return load_yaml(path)

    @staticmethod
    def load_secrets() -> dict[str, Any]:
        config_path = Path("config/secrets.yaml")
        if config_path.exists():
            return load_yaml(config_path)

        tencent = {
            "secret_id": os.getenv("COS_SECRET_ID", ""),
            "secret_key": os.getenv("COS_SECRET_KEY", ""),
            "bucket": os.getenv("COS_BUCKET", ""),
            "region": os.getenv("COS_REGION", ""),
        }
        return {"tencent": tencent, "cos": {"raw_temp_bucket": tencent["bucket"]}}
