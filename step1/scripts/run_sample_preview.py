from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timedelta
import json
from pathlib import Path
import sys
import time
from uuid import uuid4

from tqdm import tqdm

# Ensure `app` package is importable when running via `python scripts/run_sample_preview.py`.
ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.services.pipeline_service import PipelineService
from app.utils.config_loader import load_yaml
from app.utils.hf_env import configure_hf_environment
from app.utils.report_window import build_report_window


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run a real-source preview with capped items per source.")
    parser.add_argument("--date", help="Business date in YYYY-MM-DD. Default: previous natural day in configured timezone")
    parser.add_argument(
        "--max-per-source",
        "--per-source",
        dest="max_per_source",
        type=int,
        default=5,
        help="Maximum items kept per source (<=0 means no per-source cap)",
    )
    parser.add_argument(
        "--fallback-window-hours",
        type=int,
        default=168,
        help="If one source returns too few records, retry that source with this wider window (hours)",
    )
    parser.add_argument(
        "--skip-cos-upload",
        action="store_true",
        help="Do not upload sampled raw HTML to COS during preview run",
    )
    return parser


def main() -> None:
    start_time = time.time()
    args = _build_parser().parse_args()

    settings = load_yaml("config/settings.yaml")
    sources = load_yaml("config/sources.yaml")
    secrets = load_yaml("config/secrets.yaml")
    configure_hf_environment(secrets)

    pipeline = PipelineService(settings=settings, sources=sources, secrets=secrets)

    report_date_key, window_start, window_end, tz_name = build_report_window(
        settings.get("timezone"),
        report_date=args.date,
    )

    print(f"\n{'='*60}")
    print(f"新闻聚合流水线预览")
    print(f"{'='*60}")
    print(f"业务日期: {report_date_key} ({tz_name})")
    print(f"时间窗口: {window_start.strftime('%Y-%m-%d %H:%M')} ~ {window_end.strftime('%Y-%m-%d %H:%M')} [左闭右开)")
    no_cap = int(args.max_per_source) <= 0
    if no_cap:
        print("每源上限: 无限制")
    else:
        print(f"每源上限: {args.max_per_source} 条")
    print(f"{'='*60}\n")

    sampled: list = []
    counts: dict[str, int] = defaultdict(int)
    fetched_total = 0
    switches = settings.get("sources", {})
    fallback_start = window_end - timedelta(hours=int(args.fallback_window_hours))

    print("[1/7] 数据抓取中...")
    enabled_adapters = [a for a in pipeline.fetch_service.adapters if switches.get(f"{a.source_name}_enabled", True)]
    
    for adapter in tqdm(enabled_adapters, desc="  抓取进度", unit="源"):
        rows = []
        try:
            rows = adapter.fetch(window_start, window_end, sources)
        except Exception:
            rows = []

        # If capped mode and not enough recent data, widen the window for this source only.
        if (not no_cap) and len(rows) < int(args.max_per_source):
            try:
                rows = adapter.fetch(fallback_start, window_end, sources)
            except Exception:
                pass

        fetched_total += len(rows)
        seen_doc_ids = set()
        for item in rows:
            doc_id = item.source_doc_id or item.source_url
            if doc_id in seen_doc_ids:
                continue
            seen_doc_ids.add(doc_id)
            if (not no_cap) and counts[adapter.source_name] >= int(args.max_per_source):
                continue
            sampled.append(item)
            counts[adapter.source_name] += 1

    fetch_time = time.time()
    print(f"[1/7] 抓取完成: {fetched_total} 条原始 → {len(sampled)} 条采样 | 耗时 {fetch_time - start_time:.1f}s")
    print(f"  各源分布: {dict(counts)}\n")

    if not args.skip_cos_upload:
        print("[2/7] 上传 COS 原始数据...")
        raw_bucket = secrets.get("cos", {}).get("raw_temp_bucket", "")
        for item in tqdm(sampled, desc="  上传进度", unit="条"):
            if not item.raw_html:
                continue
            prefix = pipeline._raw_prefix_for_source(item.source_name)
            key = f"{prefix}/{report_date_key.replace('-', '')}/{uuid4().hex}.html"
            stored_key = pipeline.cos_client.upload_text(raw_bucket, key, item.raw_html)
            item.source_doc_id = item.source_doc_id or stored_key
            item.raw_object_key = stored_key
        cos_time = time.time()
        print(f"[2/7] COS 上传完成 | 耗时 {cos_time - fetch_time:.1f}s\n")
    else:
        cos_time = fetch_time

    print("[3/7] 数据标准化...")
    normalized = pipeline.normalize_service.run(sampled)
    norm_time = time.time()
    print(f"[3/7] 标准化完成 | 耗时 {norm_time - cos_time:.1f}s\n")

    pipeline_cfg = settings.get("pipeline", {})

    # Translation stage (optional).
    if pipeline_cfg.get("translation_enabled", True):
        print("[4/7] 开始翻译...")
        translated = pipeline.translate_service.run(normalized)
        trans_time = time.time()
        print(f"[4/7] 翻译完成 | 耗时 {trans_time - norm_time:.1f}s\n")
    else:
        translated = normalized
        trans_time = norm_time

    # Clustering stage (optional).
    if pipeline_cfg.get("clustering_enabled", True):
        print("[5/7] 开始聚类...")
        clustered_items, clusters = pipeline.cluster_service.run(translated)
        cluster_time = time.time()
        print(f"[5/7] 聚类完成 | 耗时 {cluster_time - trans_time:.1f}s\n")
    else:
        clustered_items = translated
        clusters = []
        cluster_time = trans_time

    # Importance stage (optional).
    if pipeline_cfg.get("importance_enabled", True):
        print("[6/7] 评估重要性...")
        scored = pipeline.importance_service.run(
            clustered_items,
            min_score=int(settings.get("thresholds", {}).get("importance_min", 60)),
        )
        import_time = time.time()
        print(f"[6/7] 重要性评估完成 | 耗时 {import_time - cluster_time:.1f}s\n")
    else:
        scored = clustered_items
        import_time = cluster_time

    # Summary stage (optional).
    if pipeline_cfg.get("summary_enabled", True):
        print("[7/7] 生成摘要...")
        summarized = pipeline.summary_service.run(scored)
        summary_time = time.time()
        print(f"[7/7] 摘要生成完成 | 耗时 {summary_time - import_time:.1f}s\n")
    else:
        summarized = scored
        summary_time = import_time

    # Sentiment stage (optional).
    if pipeline_cfg.get("sentiment_enabled", True):
        sensed = pipeline.sentiment_service.run(summarized)
    else:
        sensed = summarized

    print("后处理中（排序、报告生成）...")
    report_candidates = []
    for item in sensed:
        bucket = item.get("bucket_type")
        if bucket in {"CN_WEB", "INTL_WEB"} and not item.get("importance_pass", False):
            continue
        report_candidates.append(item)

    ranked = pipeline.ranking_service.run(report_candidates)
    final_items = pipeline.retention_service.mark_expired(
        ranked,
        retention_days=int(settings.get("raw_retention_days", 7)),
    )

    run_id = f"preview-{uuid4().hex[:8]}"
    html = pipeline.report_service.render_latest(run_id=run_id, items=final_items)
    date_key = report_date_key
    pipeline.report_service.persist_latest(html, date_key=date_key)

    # Keep preview behavior aligned with production output contract for Agent usage.
    cluster_map: dict[str, list[dict]] = {}
    for item in final_items:
        cid = item.get("cluster_id", "")
        if cid:
            cluster_map.setdefault(cid, []).append(item)
    structured_paths = pipeline.report_service.persist_structured_data(
        run_id=run_id,
        date_key=date_key,
        items=final_items,
        cluster_map=cluster_map,
        metadata={
            "mode": "live_preview",
            "window": {
                "start": window_start.isoformat(),
                "end": window_end.isoformat(),
            },
            "report_date": report_date_key,
            "sampling": {
                "max_per_source": int(args.max_per_source),
                "fallback_window_hours": int(args.fallback_window_hours),
            },
        },
    )

    end_time = time.time()
    total_time = end_time - start_time

    print(f"\n{'='*60}")
    print(f"流水线执行完成")
    print(f"{'='*60}")
    print(f"总耗时: {total_time:.1f}s ({total_time/60:.1f}分钟)")
    print(f"  抓取: {fetch_time - start_time:.1f}s")
    print(f"  翻译: {trans_time - norm_time:.1f}s")
    print(f"  聚类: {cluster_time - trans_time:.1f}s")
    print(f"  摘要: {summary_time - import_time:.1f}s")
    print(f"{'='*60}\n")

    result = {
        "run_id": run_id,
        "mode": "live_preview",
        "report_date": report_date_key,
        "window_start": window_start.isoformat(),
        "window_end": window_end.isoformat(),
        "fetched_total": fetched_total,
        "sampled_total": len(sampled),
        "sampled_by_source": dict(counts),
        "cluster_count": len(clusters),
        "reported": len(final_items),
        "report_path": "reports/latest.html",
        "report_json_path": "reports/latest.json",
        "dossier_dir": f"reports/articles/{date_key}",
        "structured_paths": structured_paths,
        "timing": {
            "fetch": round(fetch_time - start_time, 1),
            "translate": round(trans_time - norm_time, 1),
            "cluster": round(cluster_time - trans_time, 1),
            "summary": round(summary_time - import_time, 1),
            "total": round(total_time, 1),
        },
    }

    out = Path("data/runtime_cache")
    out.mkdir(parents=True, exist_ok=True)
    (out / "sample_preview_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
