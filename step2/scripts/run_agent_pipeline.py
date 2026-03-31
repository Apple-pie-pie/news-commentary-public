from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agent_pipeline.main import run_pipeline
from app.common.settings import load_settings


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    settings = load_settings(root)
    result = run_pipeline(settings)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
