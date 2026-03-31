from __future__ import annotations

import argparse
import json
import os
from datetime import datetime
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from step0.shared_config import apply_env_file, build_local_paths
from step2.app.agent_pipeline.storage import upload_directory_to_cos


def _require(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"missing required env var: {name}")
    return value


def _resolve_bucket() -> str:
    bucket = os.getenv("COS_BUCKET", "").strip()
    if bucket:
        os.environ.setdefault("COS_OUTPUT_BUCKET", bucket)
        return bucket

    bucket = os.getenv("COS_OUTPUT_BUCKET", "").strip()
    if bucket:
        return bucket

    raise RuntimeError("missing COS bucket: set COS_BUCKET or COS_OUTPUT_BUCKET")


def _build_remote_prefix(cli_prefix: str | None) -> str:
    base_prefix = (cli_prefix or "").strip().strip("/")
    if not base_prefix:
        base_prefix = os.getenv("COS_ARTIFACT_PREFIX", "news-integration-and-commentary").strip().strip("/")
    if not base_prefix:
        base_prefix = "news-integration-and-commentary"
    return f"{base_prefix}/latest"


def _write_manifest(outputs_dir: Path, payload: dict[str, object]) -> Path:
    outputs_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = outputs_dir / "latest_upload.json"
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload final local artifacts to Tencent COS.")
    parser.add_argument("--source-dir", default="", help="Local directory to upload. Defaults to step/artifacts/latest.")
    parser.add_argument("--remote-prefix", default="", help="Remote COS prefix root. The script uploads into <prefix>/latest/.")
    args = parser.parse_args()

    apply_env_file(override=False)
    paths = build_local_paths()

    _require("COS_SECRET_ID")
    _require("COS_SECRET_KEY")
    region = _require("COS_REGION")
    bucket = _resolve_bucket()

    source_dir = Path(args.source_dir).expanduser() if args.source_dir else paths["latest_artifacts"]
    if not source_dir.is_absolute():
        source_dir = (ROOT_DIR / source_dir).resolve()
    if not source_dir.exists() or not source_dir.is_dir():
        raise RuntimeError(f"source directory not found: {source_dir}")

    remote_prefix = _build_remote_prefix(args.remote_prefix)
    upload_result = upload_directory_to_cos(source_dir, remote_prefix, bucket=bucket)

    payload = {
        "uploaded_at": datetime.now().isoformat(timespec="seconds"),
        "source_dir": str(source_dir),
        "bucket": bucket,
        "region": region,
        "remote_prefix": remote_prefix,
        "uploaded_count": upload_result.get("uploaded_count", 0),
        "uploaded": upload_result.get("uploaded", []),
    }
    manifest_path = _write_manifest(paths["step5_outputs"], payload)

    print(f"cos_bucket={bucket}")
    print(f"cos_region={region}")
    print(f"cos_remote_prefix={remote_prefix}")
    print(f"uploaded_count={payload['uploaded_count']}")
    print(f"upload_manifest={manifest_path}")


if __name__ == "__main__":
    main()