from __future__ import annotations

import json
import logging
from pathlib import Path


def setup_logger(log_file: Path) -> logging.Logger:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("news_agent_pipeline")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)
    return logger


def write_json(path: Path, data: dict) -> None:
    # Write markdown only; do not keep json files on disk.
    path.parent.mkdir(parents=True, exist_ok=True)
    md_path = path.with_suffix(".md")
    title = path.stem
    md = (
        f"# {title}\n\n"
        "```json\n"
        + json.dumps(data, ensure_ascii=False, indent=2)
        + "\n```\n"
    )
    md_path.write_text(md, encoding="utf-8")


def write_markdown(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text or "", encoding="utf-8")
