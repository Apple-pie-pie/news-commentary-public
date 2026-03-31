from __future__ import annotations

from datetime import datetime, timedelta
from uuid import uuid4
from urllib.parse import quote
from html import escape
import gc

from app.services.fetch_service import FetchService
from app.services.normalize_service import NormalizeService
from app.services.translate_service import TranslateService
from app.services.cluster_service import ClusterService
from app.services.importance_service import ImportanceService
from app.services.summary_service import SummaryService
from app.services.sentiment_service import SentimentService
from app.services.ranking_service import RankingService
from app.services.retention_service import RetentionService
from app.services.report_service import ReportService
from app.services.mail_service import MailService
from app.storage import schemas
from app.storage.db import SessionLocal
from app.storage.repositories.document_repository import DocumentRepository
from app.storage.repositories.report_repository import ReportRepository
from app.utils.cos_client import COSClient
from app.utils.report_window import build_report_window


class PipelineService:
    def __init__(self, settings: dict, sources: dict, secrets: dict):
        self.settings = settings
        self.sources = sources
        self.secrets = secrets
        self.models_cfg = secrets.get("models", {})
        self.thresholds_cfg = settings.get("thresholds", {})
        self.fetch_service = FetchService()
        self.normalize_service = NormalizeService()
        self._translate_service: TranslateService | None = None
        self._cluster_service: ClusterService | None = None
        self._importance_service: ImportanceService | None = None
        self._summary_service: SummaryService | None = None
        self._sentiment_service: SentimentService | None = None
        self.ranking_service = RankingService()
        self.retention_service = RetentionService()
        self.report_service = ReportService()
        self.mail_service = MailService()
        self.cos_client = COSClient(secrets=secrets)

    @property
    def translate_service(self) -> TranslateService:
        if self._translate_service is None:
            # Use dedicated translation model path if provided; fallback to TranslationRunner default.
            self._translate_service = TranslateService(model_path=self.models_cfg.get("translation_path", ""))
        return self._translate_service

    @staticmethod
    def _release_cuda_cache() -> None:
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.ipc_collect()
        except Exception:
            pass

    def _release_heavy_services(self, *service_names: str) -> None:
        for name in service_names:
            if hasattr(self, name):
                setattr(self, name, None)
        gc.collect()
        self._release_cuda_cache()

    @property
    def cluster_service(self) -> ClusterService:
        if self._cluster_service is None:
            try:
                self._cluster_service = ClusterService(
                    bge_model=self.models_cfg.get("bge_path", "BAAI/bge-m3"),
                    reranker_model=self.models_cfg.get("reranker_path", "BAAI/bge-reranker-v2-m3"),
                    similarity_min=float(self.thresholds_cfg.get("cluster_similarity_min", 0.84)),
                    rerank_similarity_upper=float(self.thresholds_cfg.get("cluster_rerank_similarity_upper", 0.94)),
                    rerank_min=float(self.thresholds_cfg.get("cluster_rerank_min", 0.60)),
                    no_bucket=bool(self.settings.get("runtime", {}).get("cluster_no_bucket", True)),
                    embed_batch_size=int(self.settings.get("runtime", {}).get("embed_batch_size", 384)),
                    rerank_batch_size=int(self.settings.get("runtime", {}).get("rerank_batch_size", 256)),
                    use_reranker=bool(self.settings.get("runtime", {}).get("use_reranker", False)),
                )
            except TypeError:
                # Backward compatibility for older ClusterService signatures on remote hosts.
                self._cluster_service = ClusterService(
                    bge_model=self.models_cfg.get("bge_path", "BAAI/bge-m3"),
                    reranker_model=self.models_cfg.get("reranker_path", "BAAI/bge-reranker-v2-m3"),
                )
                if hasattr(self._cluster_service, "similarity_min"):
                    self._cluster_service.similarity_min = float(
                        self.thresholds_cfg.get("cluster_similarity_min", 0.84)
                    )
                if hasattr(self._cluster_service, "rerank_similarity_upper"):
                    self._cluster_service.rerank_similarity_upper = float(
                        self.thresholds_cfg.get("cluster_rerank_similarity_upper", 0.94)
                    )
                if hasattr(self._cluster_service, "rerank_min"):
                    self._cluster_service.rerank_min = float(self.thresholds_cfg.get("cluster_rerank_min", 0.60))
        return self._cluster_service

    @property
    def importance_service(self) -> ImportanceService:
        if self._importance_service is None:
            self._importance_service = ImportanceService(
                model_name=self.models_cfg.get("reranker_path", "BAAI/bge-reranker-v2-m3")
            )
        return self._importance_service

    @property
    def summary_service(self) -> SummaryService:
        if self._summary_service is None:
            self._summary_service = SummaryService(model_path=self.models_cfg.get("qwen_path", ""))
        return self._summary_service

    @property
    def sentiment_service(self) -> SentimentService:
        if self._sentiment_service is None:
            self._sentiment_service = SentimentService(
                model_name=self.models_cfg.get("sentiment_path", "cardiffnlp/twitter-xlm-roberta-base-sentiment"),
                coefficient=float(self.settings.get("runtime", {}).get("sentiment_coefficient", 1.0)),
            )
        return self._sentiment_service

    def _raw_prefix_for_source(self, source_name: str) -> str:
        if source_name in {"cctv", "xinhua", "guardian"}:
            return "raw/web"
        if source_name == "outlook":
            return "raw/mail"
        return "raw/substack"

    def _build_cos_public_url(self, bucket: str, key: str) -> str:
        if not bucket or not key:
            return ""
        region = str(self.secrets.get("tencent", {}).get("region", "")).strip()
        if not region:
            return ""
        encoded_key = quote(key, safe="/")
        return f"https://{bucket}.cos.{region}.myqcloud.com/{encoded_key}"

    def run_once(self, report_date: str | None = None) -> dict:
        run_id = uuid4().hex[:12]
        report_date_key, window_start, window_end, tz_name = build_report_window(
            self.settings.get("timezone"),
            report_date=report_date,
        )
        print(f"[流程] 业务日期({tz_name}): {report_date_key}")
        print(f"[流程] 时间窗口({tz_name}): {window_start} ~ {window_end} [左闭右开)")
        dry_run_only = bool(self.settings.get("runtime", {}).get("dry_run_only", True))
        switches = dict(self.settings.get("sources", {}))
        # Hard-force policy: always use only Tushare as fetch source.
        switches = {k: False for k in switches}
        switches["tushare_enabled"] = True
        print("[策略] 强制仅使用数据源：tushare")

        raw_items = self.fetch_service.run(
            window_start=window_start,
            window_end=window_end,
            sources=self.sources,
            switches=switches,
            dry_run_only=dry_run_only,
        )
        raw_total = len(raw_items)
        raw_items = [x for x in raw_items if str(getattr(x, "source_name", "")) == "tushare"]
        if len(raw_items) != raw_total:
            print(f"[策略] 非 tushare 抓取结果已删除: {raw_total - len(raw_items)} 条")
        print(f"[流程] 抓取完成: {len(raw_items)} 条")

        # Upload raw html snapshot to COS (or local mock fallback) in live mode.
        raw_bucket = self.secrets.get("cos", {}).get("raw_temp_bucket", "")
        upload_raw_html = bool(self.settings.get("runtime", {}).get("upload_raw_html", False))
        if not dry_run_only and upload_raw_html:
            print(f"[流程] 开始上传原文快照到 COS: {len(raw_items)} 条")
            for item in raw_items:
                if not item.raw_html:
                    continue
                prefix = self._raw_prefix_for_source(item.source_name)
                key = f"{prefix}/{report_date_key.replace('-', '')}/{uuid4().hex}.html"
                stored_key = self.cos_client.upload_text(raw_bucket, key, item.raw_html)
                item.source_doc_id = item.source_doc_id or stored_key
                item.raw_object_key = stored_key
            print("[流程] 原文快照上传完成")
        elif not dry_run_only:
            print("[流程] 已跳过原文快照上传（runtime.upload_raw_html=false）")

        print("[流程] 开始标准化...")
        normalized = self.normalize_service.run(raw_items)
        print(f"[流程] 标准化完成: {len(normalized)} 条")

        pipeline_cfg = self.settings.get("pipeline", {})

        # Translation stage (optional).
        if pipeline_cfg.get("translation_enabled", True):
            translated = self.translate_service.run(normalized)
        else:
            translated = normalized
        self._release_heavy_services("_translate_service")

        # Clustering stage (optional).
        if pipeline_cfg.get("clustering_enabled", True):
            clustered_items, _clusters = self.cluster_service.run(translated)
        else:
            clustered_items = translated
        self._release_heavy_services("_cluster_service")

        # Importance stage (optional).
        if pipeline_cfg.get("importance_enabled", True):
            scored = self.importance_service.run(clustered_items, min_score=int(self.settings["thresholds"]["importance_min"]))
        else:
            scored = clustered_items
        self._release_heavy_services("_importance_service")

        # Hard policy: keep tushare only for all downstream analysis/report output.
        report_candidates = []
        for item in scored:
            if item.get("source_name") != "tushare":
                continue
            bucket = item.get("bucket_type")
            if bucket in {"CN_WEB", "INTL_WEB"} and not item.get("importance_pass", False):
                continue
            report_candidates.append(item)

        print(f"[流程] 进入摘要/情感阶段: {len(report_candidates)} 条")

        # Summary stage (optional) - only for report candidates.
        if pipeline_cfg.get("summary_enabled", True):
            summarized = self.summary_service.run(report_candidates)
        else:
            summarized = report_candidates
        self._release_heavy_services("_summary_service")

        # Sentiment stage (optional) - only for report candidates.
        if pipeline_cfg.get("sentiment_enabled", True):
            sensed = self.sentiment_service.run(summarized)
        else:
            sensed = summarized
        self._release_heavy_services("_sentiment_service")

        ranked = self.ranking_service.run(sensed)
        final_items = self.retention_service.mark_expired(ranked, retention_days=int(self.settings.get("raw_retention_days", 7)))

        render_items: list[dict] = []

        with SessionLocal() as db:
            doc_repo = DocumentRepository(db)
            report_repo = ReportRepository(db)
            report_repo.upsert_run(
                schemas.ReportRun(
                    run_id=run_id,
                    window_start=window_start,
                    window_end=window_end,
                    started_at=window_end,
                    finished_at=datetime.now(),
                    status="success",
                )
            )

            report_items = []
            for item in final_items:
                doc = doc_repo.add_document(
                    {
                        "bucket_type": item.get("bucket_type", "MAIL_SUBS"),
                        "source_name": item.get("source_name", "unknown"),
                        "source_doc_id": item.get("source_doc_id", ""),
                        "source_url": item.get("source_url", ""),
                        "title_original": item.get("title_original", ""),
                        "title_zh_cn": item.get("title_zh_cn", item.get("title_original", "")),
                        "language_code": item.get("language_code", "unknown"),
                        "publish_time": item.get("publish_time"),
                        "fetch_time": item.get("fetch_time"),
                        "analysis_text_zh": item.get("analysis_text_zh", ""),
                        "cluster_id": item.get("cluster_id", ""),
                        "is_representative": bool(item.get("is_representative", True)),
                        "importance_score": float(item.get("importance_score", 50.0)),
                        "sentiment_score": float(item.get("sentiment_score", 50.0)),
                        "status": "active",
                        "raw_object_key": item.get("raw_object_key", ""),
                        "cache_expire_at": window_end + timedelta(days=int(self.settings.get("raw_retention_days", 7))),
                        "normalized_text_hash": item.get("normalized_text_hash", ""),
                    }
                )
                doc_repo.add_body(
                    {
                        "document_id": doc.id,
                        "body_original": item.get("body_original", "") if item.get("is_representative", False) else "",
                        "body_zh_cn": item.get("body_zh_cn", "") if item.get("is_representative", False) else "",
                        "body_preview": item.get("digest_text", "")[:500],
                        "is_persisted": True,
                        "storage_mode": item.get("storage_mode", "persisted") if item.get("is_representative", False) else "preview",
                    }
                )
                render_items.append({**item, "document_id": doc.id})
                report_items.append(
                    {
                        "bucket_type": item.get("bucket_type", "MAIL_SUBS"),
                        "cluster_id": item.get("cluster_id", ""),
                        "display_title": item.get("title_zh_cn", item.get("title_original", "")),
                        "display_summary": item.get("digest_text", ""),
                        "display_order": int(item.get("display_order", 1)),
                    }
                )

            report_repo.replace_items(run_id, report_items)
            db.commit()

        raw_bucket = str(self.secrets.get("cos", {}).get("raw_temp_bucket", "")).strip()
        for item in render_items:
            raw_key = str(item.get("raw_object_key", "") or "").strip()
            detail_url = self._build_cos_public_url(raw_bucket, raw_key)
            if detail_url:
                item["detail_url"] = detail_url
            elif item.get("document_id"):
                item["detail_url"] = f"/report/article/{item['document_id']}"
            elif item.get("source_url"):
                item["detail_url"] = item["source_url"]
            else:
                item["detail_url"] = ""

        # 生成人机可读文档（Markdown）
        report_doc = self.report_service.render_latest(run_id=run_id, items=render_items)
        self.report_service.persist_latest(report_doc, date_key=report_date_key)

        # 构建簇映射（用于相关文章）
        cluster_map: dict[str, list[dict]] = {}
        for item in render_items:
            cluster_id = item.get("cluster_id", "")
            if cluster_id:
                if cluster_id not in cluster_map:
                    cluster_map[cluster_id] = []
                cluster_map[cluster_id].append(item)

        # 生成结构化 JSON 数据（用于后续 agent 工作流）
        metadata = {
            "pipeline": {
                "translate_enabled": pipeline_cfg.get("translate_enabled", True),
                "cluster_enabled": pipeline_cfg.get("cluster_enabled", True),
                "importance_enabled": pipeline_cfg.get("importance_enabled", True),
                "summary_enabled": pipeline_cfg.get("summary_enabled", True),
                "sentiment_enabled": pipeline_cfg.get("sentiment_enabled", True),
            },
            "window": {
                "start": window_start.isoformat(),
                "end": window_end.isoformat(),
            },
            "report_date": report_date_key,
        }
        self.report_service.persist_structured_data(
            run_id=run_id,
            date_key=report_date_key,
            items=render_items,
            cluster_map=cluster_map,
            metadata=metadata,
            generate_article_dossiers=bool(self.settings.get("runtime", {}).get("generate_article_dossiers", False)),
        )

        if bool(self.settings.get("runtime", {}).get("send_mail", False)):
            recipients: list[str] = []
            with SessionLocal() as db:
                enabled = (
                    db.query(schemas.MailTarget)
                    .filter(schemas.MailTarget.enabled == True)  # noqa: E712
                    .all()
                )
                recipients = [x.email for x in enabled if x.email]
            if not recipients:
                recipients = self.settings.get("mail", {}).get("default_recipients", [])

            mail_html = (
                "<html><body><pre style='white-space:pre-wrap;line-height:1.5;'>"
                + escape(report_doc)
                + "</pre></body></html>"
            )
            self.mail_service.send_daily(
                subject=f"News Hub Daily {report_date_key}",
                html=mail_html,
                recipients=recipients,
            )

        return {
            "run_id": run_id,
            "mode": "dry_run_only" if dry_run_only else "live",
            "report_date": report_date_key,
            "window_start": window_start.isoformat(),
            "window_end": window_end.isoformat(),
            "fetched": len(raw_items),
            "reported": len(final_items),
        }
