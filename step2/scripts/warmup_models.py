from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agent_pipeline.hf_client import HFClient
from app.common.settings import load_settings


def warm(client: HFClient, model: str) -> None:
    client.download_model(model)
    client.chat_text(model=model, prompt="ping", temperature=0.0, use_system_prompt=False)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    settings = load_settings(root)
    client = HFClient(timeout_seconds=settings.runtime.timeout_seconds, max_retries=settings.runtime.max_retries)
    models = [
        settings.models.agent_a,
        settings.models.agent_b,
        settings.models.agent_c,
    ]
    seen: set[str] = set()
    for model in models:
        if model in seen:
            continue
        seen.add(model)
        warm(client, model)
        print(f"warmed: {model}")


if __name__ == "__main__":
    main()
