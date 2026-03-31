from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
from typing import Any



DEFAULT_COS_REGION = "ap-guangzhou"
DEFAULT_COS_INPUT_BUCKET = ""
DEFAULT_COS_OUTPUT_BUCKET = ""
DEFAULT_COS_PREFIX = ""
DEFAULT_COS_OUTPUT_PREFIX = ""
DEFAULT_COS_SECRET_ID = ""
DEFAULT_COS_SECRET_KEY = ""
DEFAULT_COS_SESSION_TOKEN = ""


def archive_run_local(run_dir: Path, archive_root: Path) -> Path:
    archive_root.mkdir(parents=True, exist_ok=True)
    target = archive_root / run_dir.name
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(run_dir, target)
    return target


def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"missing required env var: {name}")
    return value


def _cos_client() -> tuple[Any, str, str, str | None]:
    try:
        from qcloud_cos import CosConfig, CosS3Client
    except ImportError as exc:
        raise RuntimeError("qcloud_cos is not installed; COS functions are disabled in local-only mode") from exc

    secret_id = os.getenv("COS_SECRET_ID", "").strip() or DEFAULT_COS_SECRET_ID.strip()
    secret_key = os.getenv("COS_SECRET_KEY", "").strip() or DEFAULT_COS_SECRET_KEY.strip()
    if not secret_id:
        raise RuntimeError("missing COS secret id: set COS_SECRET_ID or DEFAULT_COS_SECRET_ID")
    if not secret_key:
        raise RuntimeError("missing COS secret key: set COS_SECRET_KEY or DEFAULT_COS_SECRET_KEY")

    region = os.getenv("COS_REGION", DEFAULT_COS_REGION).strip() or DEFAULT_COS_REGION
    token = os.getenv("COS_SESSION_TOKEN", "").strip() or DEFAULT_COS_SESSION_TOKEN.strip() or None

    config = CosConfig(Region=region, SecretId=secret_id, SecretKey=secret_key, Token=token)
    return CosS3Client(config), region, secret_id, token


def _join_key(prefix: str, key: str) -> str:
    p = (prefix or "").strip("/")
    k = key.strip("/")
    return f"{p}/{k}" if p else k


def _list_keys(client: CosS3Client, bucket: str, prefix: str) -> list[str]:
    keys: list[str] = []
    marker = ""
    while True:
        response = client.list_objects(Bucket=bucket, Prefix=prefix, Marker=marker, MaxKeys=1000)
        for item in response.get("Contents", []) or []:
            key = item.get("Key")
            if key:
                keys.append(str(key))
        truncated = str(response.get("IsTruncated", "false")).lower() == "true"
        if not truncated:
            break
        marker = str(response.get("NextMarker", ""))
        if not marker:
            break
    return keys


def upload_directory_to_cos(local_path: Path, remote_prefix: str, bucket: str | None = None) -> dict[str, Any]:
    client, _, _, _ = _cos_client()
    target_bucket = bucket or os.getenv("COS_OUTPUT_BUCKET", DEFAULT_COS_OUTPUT_BUCKET).strip() or DEFAULT_COS_OUTPUT_BUCKET
    if not target_bucket:
        raise RuntimeError("missing COS output bucket")

    uploaded: list[str] = []
    root = local_path.resolve()
    for fp in root.rglob("*"):
        if not fp.is_file():
            continue
        rel = fp.relative_to(root).as_posix()
        key = _join_key(remote_prefix, rel)
        client.upload_file(
            Bucket=target_bucket,
            LocalFilePath=str(fp),
            Key=key,
            PartSize=10,
            MAXThread=4,
            EnableMD5=True,
        )
        uploaded.append(key)

    return {
        "status": "ok",
        "bucket": target_bucket,
        "remote_prefix": remote_prefix,
        "uploaded_count": len(uploaded),
        "uploaded": uploaded,
    }


def _download_one(client: CosS3Client, bucket: str, key: str, local_path: Path) -> None:
    local_path.parent.mkdir(parents=True, exist_ok=True)
    client.download_file(Bucket=bucket, Key=key, DestFilePath=str(local_path))


def sync_reports_inputs_from_cos(local_reports_dir: Path, cos_prefix: str = "") -> dict[str, Any]:
    """
    Download only whitelisted input paths:
    - reports/final/latest.md
    - reports/latest.json
    - latest reports/YYYY/MM/DD/latest.json
    - latest day result-*.json
    - latest day reports/YYYY-MM-DD/report_*.json (or legacy article_*.json)
    """
    client, _, _, _ = _cos_client()
    bucket = os.getenv("COS_INPUT_BUCKET", DEFAULT_COS_INPUT_BUCKET).strip() or DEFAULT_COS_INPUT_BUCKET
    if not cos_prefix:
        cos_prefix = os.getenv("COS_PREFIX", DEFAULT_COS_PREFIX)

    downloaded: list[str] = []
    skipped_optional = 0

    def pull(rel_key: str) -> None:
        key = _join_key(cos_prefix, rel_key)
        local = local_reports_dir.parent / rel_key
        try:
            _download_one(client, bucket, key, local)
            downloaded.append(rel_key)
        except Exception:
            # Optional inputs may not exist; continue.
            nonlocal skipped_optional
            skipped_optional += 1

    pull("reports/final/latest.md")
    pull("reports/latest.json")

    all_keys = _list_keys(client, bucket, _join_key(cos_prefix, "reports/"))
    daily_latest_pattern = re.compile(r"(^|/)reports/\d{4}/\d{2}/\d{2}/latest\.json$")
    day_candidates = [k for k in all_keys if daily_latest_pattern.search(k)]

    latest_day_rel = None
    if day_candidates:
        day_candidates.sort()
        latest_day_key = day_candidates[-1]
        latest_day_rel = latest_day_key.split("reports/", 1)[1]
        pull(f"reports/{latest_day_rel}")

    # Keep sync lightweight by default: do not pull every article/result file.
    # If needed, set COS_SYNC_FULL=1 to fetch day-level result/article files.
    if latest_day_rel and os.getenv("COS_SYNC_FULL", "0") == "1":
        day_dir = f"reports/{latest_day_rel.rsplit('/', 1)[0]}/"
        result_pattern = re.compile(rf"(^|/){re.escape(day_dir)}result-[^/]+\.json$")
        article_pattern = re.compile(rf"(^|/){re.escape(day_dir)}articles/\d{{4}}-\d{{2}}-\d{{2}}/article_[^/]+\.json$")
        report_pattern = re.compile(rf"(^|/){re.escape(day_dir)}reports/\d{{4}}-\d{{2}}-\d{{2}}/report_[^/]+\.json$")

        for key in all_keys:
            if result_pattern.search(key) or article_pattern.search(key) or report_pattern.search(key):
                rel = key.split("reports/", 1)[1]
                pull(f"reports/{rel}")

    verbose = os.getenv("COS_SYNC_VERBOSE", "0") == "1"
    result = {
        "status": "ok",
        "bucket": bucket,
        "cos_prefix": cos_prefix,
        "downloaded_count": len(downloaded),
        "skipped_optional": skipped_optional,
        "sync_full": os.getenv("COS_SYNC_FULL", "0") == "1",
    }
    if verbose:
        result["downloaded"] = downloaded
    else:
        result["downloaded_preview"] = downloaded[:10]
    return result
