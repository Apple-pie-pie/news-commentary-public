import os
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
	sys.path.insert(0, str(ROOT_DIR))

from step0.shared_config import apply_env_file, build_local_paths

apply_env_file()
LOCAL_PATHS = build_local_paths()

# =========================
# Public configuration (non-secret)
# =========================
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.qq.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465") or "465")
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
FROM_EMAIL = os.getenv("FROM_EMAIL", os.getenv("SMTP_FROM_EMAIL", ""))
TO_EMAIL = os.getenv("TO_EMAIL", "")

# Local-only source mode.
SOURCE_TYPE = "local"

TARGET_DIR = str(LOCAL_PATHS["latest_artifacts"])
TARGET_TXT_NAME = "final_analysis_report.md"

EXTRA_ATTACH_NAMES = ["news_digest.md"]

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}

SUBJECT_PREFIX = "Auto News Report"
