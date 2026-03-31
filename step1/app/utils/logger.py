from __future__ import annotations

from pathlib import Path
from loguru import logger


def setup_logger() -> None:
    Path("data/logs").mkdir(parents=True, exist_ok=True)
    logger.remove()
    logger.add("data/logs/app.log", rotation="10 MB", retention="7 days", enqueue=True)
    logger.add(lambda msg: print(msg, end=""))
