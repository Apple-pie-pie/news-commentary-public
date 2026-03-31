from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

from app.services.pipeline_service import PipelineService
from app.services.readiness_service import evaluate_readiness
from app.storage import schemas  # noqa: F401  # Ensure model metadata is loaded.
from app.storage.db import Base, engine
from app.utils.config_loader import load_yaml
from app.utils.hf_env import configure_hf_environment


def _acquire_lock(lock_path: Path) -> bool:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(f"pid={os.getpid()} started={datetime.now().isoformat()}\n")
        return True
    except FileExistsError:
        return False


def _release_lock(lock_path: Path) -> None:
    try:
        lock_path.unlink(missing_ok=True)
    except Exception:
        pass


def _upload_to_cloud(secrets: dict, result: dict) -> dict:
    """Upload critical files to cloud storage (Tencent COS)."""
    from app.utils.cos_client import COSClient
    
    print("\n[云存储] 开始上传关键文件...")
    cos_client = COSClient(secrets)
    tencent_cfg = secrets.get("tencent", {})
    cos_cfg = secrets.get("cos", {})
    # Prefer report/permanent bucket for final artifacts, fallback to raw bucket.
    bucket = (
        cos_cfg.get("permanent_bucket", "")
        or cos_cfg.get("raw_temp_bucket", "")
        or tencent_cfg.get("bucket", "")
    )
    
    if not bucket:
        print("[警告] 未配置腾讯云存储，跳过上传")
        return {"uploaded_paths": [], "failed": 0, "bucket": "", "skipped": True}
    
    report_date = str(result.get("report_date", "")).strip()
    date_str = report_date.replace("-", "/") if report_date else datetime.now().strftime("%Y/%m/%d")
    window_end = str(result.get("window_end", ""))
    run_id = result.get("run_id", "unknown")
    run_tag = "unknown"
    if window_end:
        # Build sortable deterministic tag like 20260311T083927 from ISO timestamp.
        run_tag = re.sub(r"[^0-9]", "", window_end)[:14]
        if len(run_tag) == 14:
            run_tag = f"{run_tag[:8]}T{run_tag[8:14]}"
        else:
            run_tag = run_id
    
    doc_prefix = "reports/final"
    files_to_upload = [
        # Human-readable document reports: all markdown docs go to one fixed folder.
        ("reports/latest.md", f"{doc_prefix}/latest.md"),
        # Immutable per-run document snapshots.
        ("reports/latest.md", f"{doc_prefix}/document-{run_id}.md"),
        ("reports/latest.md", f"{doc_prefix}/document-{run_tag}.md"),
        # Agent-readable report
        ("reports/latest.json", f"reports/{date_str}/latest.json"),
        # Stable global pointer for JSON consumers.
        ("reports/latest.json", "reports/latest.json"),
        # Run result metadata
        ("data/runtime_cache/last_run_result.json", f"reports/{date_str}/result-{run_id}.json"),
    ]

    # Date-specific report snapshots.
    if report_date:
        files_to_upload.append((f"reports/{report_date}.md", f"{doc_prefix}/{report_date}.md"))
        files_to_upload.append((f"reports/{report_date}.json", f"reports/{date_str}/{report_date}.json"))

    # Upload article dossiers is disabled by default; final report doc/json are enough.
    upload_dossiers = False
    if upload_dossiers and report_date:
        dossier_files: list[tuple[str, str]] = []
        dossier_dir = Path("reports") / "articles" / report_date
        if dossier_dir.exists():
            for dossier in sorted(dossier_dir.glob("article_*.json")):
                dossier_files.append(
                    (
                        str(dossier),
                        f"reports/{date_str}/articles/{report_date}/{dossier.name}",
                    )
                )
        files_to_upload.extend(dossier_files)
    
    # Add database backup if exists.
    backup_dir = Path("backups")
    if backup_dir.exists():
        latest_backup = max(backup_dir.glob("*.db"), default=None, key=lambda p: p.stat().st_mtime)
        if latest_backup:
            files_to_upload.append((str(latest_backup), f"backups/{date_str}/{latest_backup.name}"))
    
    uploaded_count = 0
    failed_count = 0
    uploaded_paths: list[str] = []
    for local_path, cos_key in files_to_upload:
        local_file = Path(local_path)
        if not local_file.exists():
            continue
        
        try:
            if local_file.suffix in {".html", ".json", ".md", ".txt", ".yaml", ".yml"}:
                content = local_file.read_text(encoding="utf-8")
                cos_client.upload_text(bucket, cos_key, content)
            else:
                content = local_file.read_bytes()
                cos_client.upload_bytes(bucket, cos_key, content)
            uploaded_count += 1
            uploaded_paths.append(str(local_file))
            print(f"  ✓ {local_path} → cos://{bucket}/{cos_key}")
        except Exception as e:
            failed_count += 1
            print(f"  ✗ {local_path} 上传失败: {e}")
    
    print(f"[云存储] 完成，共上传 {uploaded_count} 个文件")
    if failed_count:
        print(f"[云存储] 警告：{failed_count} 个文件上传失败，本地将保留相关文件")
    return {
        "uploaded_paths": uploaded_paths,
        "failed": failed_count,
        "bucket": bucket,
        "skipped": False,
    }


def _cleanup_local_artifacts(upload_summary: dict, result_path: Path) -> None:
    """Remove local generated artifacts after successful cloud upload; keep model files intact."""
    if upload_summary.get("skipped"):
        print("[清理] 未执行：云存储未启用")
        return
    if int(upload_summary.get("failed", 0)) > 0:
        print("[清理] 未执行：存在上传失败，保留本地文件以便排查")
        return

    to_remove: set[Path] = {Path(p) for p in upload_summary.get("uploaded_paths", [])}
    to_remove.add(result_path)

    # Remove runtime database after successful backup upload.
    data_db_dir = Path("data") / "db"
    if data_db_dir.exists():
        for db_file in data_db_dir.glob("*.db"):
            to_remove.add(db_file)

    removed_files = 0
    for path in sorted(to_remove):
        try:
            if path.exists() and path.is_file():
                path.unlink()
                removed_files += 1
        except Exception as e:
            print(f"[清理] 文件删除失败 {path}: {e}")

    # Remove generated reports and backups directories (models are outside these paths).
    removed_dirs = 0
    for dir_path in [Path("reports"), Path("backups")]:
        try:
            if dir_path.exists() and dir_path.is_dir():
                shutil.rmtree(dir_path)
                removed_dirs += 1
        except Exception as e:
            print(f"[清理] 目录删除失败 {dir_path}: {e}")

    # Keep runtime_cache root for locks; remove generated result file if still present.
    try:
        sample_preview_result = Path("data/runtime_cache/sample_preview_result.json")
        if sample_preview_result.exists():
            sample_preview_result.unlink()
    except Exception:
        pass

    print(f"[清理] 完成：删除文件 {removed_files} 个，删除目录 {removed_dirs} 个（模型目录未触碰）")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run one daily pipeline batch for AutoDL-style scheduled jobs.")
    parser.add_argument("--date", help="Business date in YYYY-MM-DD. Default: previous natural day in configured timezone")
    parser.add_argument("--result-json", default="data/runtime_cache/last_run_result.json", help="Path to write JSON result")
    parser.add_argument("--lock-file", default="data/runtime_cache/run_daily.lock", help="Lock file path")
    parser.add_argument("--with-backup", action="store_true", help="Run DB backup after pipeline succeeds")
    parser.add_argument(
        "--allow-dry-run",
        action="store_true",
        help="Allow execution even when runtime.dry_run_only=true. Default: reject dry-run in scheduled batch mode.",
    )
    parser.add_argument(
        "--ignore-smtp-readiness",
        action="store_true",
        help="Allow live run when only ses_smtp_ready is false.",
    )
    parser.add_argument(
        "--shutdown-after",
        action="store_true",
        help="Shutdown instance after successful completion (for AutoDL scheduled jobs).",
    )
    parser.add_argument(
        "--cleanup-local",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Cleanup local generated artifacts after successful cloud upload (default: true)",
    )
    return parser


def main() -> None:
    args = _build_parser().parse_args()
    lock_path = Path(args.lock_file)
    if not _acquire_lock(lock_path):
        print("run_daily skipped: another run is in progress")
        raise SystemExit(10)

    settings = load_yaml("config/settings.yaml")
    sources = load_yaml("config/sources.yaml")
    secrets = load_yaml("config/secrets.yaml")
    hf_env = configure_hf_environment(secrets)
    if hf_env.get("token_set"):
        print("[HF] Token 已从 secrets 注入环境")
    if hf_env.get("cache_dir"):
        print(f"[HF] 缓存目录: {hf_env['cache_dir']}")
    if hf_env.get("hf_transfer"):
        print("[HF] HF Transfer 加速已启用")
    readiness = evaluate_readiness(settings=settings, secrets=secrets, sources=sources)
    dry_run_only = bool(readiness.get("checks", {}).get("dry_run_only", True))

    if dry_run_only and not args.allow_dry_run:
        _release_lock(lock_path)
        print("run_daily blocked: runtime.dry_run_only=true (use --allow-dry-run to bypass)")
        raise SystemExit(11)

    if not dry_run_only and not readiness.get("all_ready_for_live", False):
        checks = readiness.get("checks", {})
        fail_keys = [k for k, v in checks.items() if k not in {"dry_run_only", "graph_ready"} and not v]
        only_smtp_failed = fail_keys == ["ses_smtp_ready"]
        if not (args.ignore_smtp_readiness and only_smtp_failed):
            _release_lock(lock_path)
            print("run_daily blocked: live mode readiness check failed")
            print(json.dumps(readiness, ensure_ascii=False))
            raise SystemExit(12)

    started = time.perf_counter()
    try:
        # Ensure SQLite schema exists, especially after local cleanup removes runtime DB files.
        Base.metadata.create_all(bind=engine)

        pipeline = PipelineService(settings=settings, sources=sources, secrets=secrets)
        result = pipeline.run_once(report_date=args.date)
        result["runner"] = {
            "started_at": datetime.now().isoformat(),
            "elapsed_sec": round(time.perf_counter() - started, 3),
            "readiness": readiness,
        }
        result_path = Path(args.result_json)
        result_path.parent.mkdir(parents=True, exist_ok=True)
        result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False))

        # Backup database if requested.
        if args.with_backup:
            from scripts.backup_db import main as backup_main
            backup_main()

        # Upload critical files to cloud storage before shutdown.
        upload_summary = _upload_to_cloud(secrets=secrets, result=result)

        if args.cleanup_local:
            _cleanup_local_artifacts(upload_summary=upload_summary, result_path=result_path)

        # Shutdown after successful completion if requested.
        if args.shutdown_after:
            print("\n[提示] 分析完成，30秒后关闭实例...")
            time.sleep(30)
            print("[执行] 关闭实例...")
            try:
                subprocess.run(["sudo", "shutdown", "-h", "now"], check=True)
            except Exception as e:
                print(f"[警告] 关闭失败: {e}")
                raise SystemExit(20)
    finally:
        _release_lock(lock_path)


if __name__ == "__main__":
    main()
