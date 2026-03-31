from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parents[2]
STEP1_ROOT = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(STEP1_ROOT) not in sys.path:
    sys.path.insert(0, str(STEP1_ROOT))

from app.services.pipeline_service import PipelineService
from app.storage import schemas  # noqa: F401
from app.storage.db import Base, engine
from app.utils.config_loader import load_yaml
from step0.shared_config import apply_env_file, apply_step1_secret_overrides


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local pipeline for one business date.")
    parser.add_argument("--date", help="Business date in YYYY-MM-DD. Default: previous natural day in configured timezone")
    args = parser.parse_args()

    apply_env_file()

    settings = load_yaml("config/settings.yaml")
    sources = load_yaml("config/sources.yaml")
    secrets = apply_step1_secret_overrides(load_yaml("config/secrets.yaml"))

    runtime = settings.setdefault("runtime", {})
    runtime["upload_raw_html"] = False
    runtime["generate_article_dossiers"] = False
    runtime["send_mail"] = False
    settings.setdefault("mail", {})["default_recipients"] = []

    Base.metadata.create_all(bind=engine)

    pipeline = PipelineService(settings=settings, sources=sources, secrets=secrets)
    result = pipeline.run_once(report_date=args.date)

    result_path = Path("data/runtime_cache/local_run_result.json")
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
