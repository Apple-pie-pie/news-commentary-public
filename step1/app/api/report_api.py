from __future__ import annotations

from pathlib import Path
from html import escape

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from app.storage.db import SessionLocal
from app.storage import schemas
from app.storage.repositories.report_repository import ReportRepository
from app.utils.config_loader import ConfigLoader
from app.utils.cos_client import COSClient
from app.utils.report_window import infer_report_date

router = APIRouter(prefix="/report", tags=["report"])


@router.get("/latest", response_class=HTMLResponse)
def report_latest() -> str:
    latest_md = Path("reports/latest.md")
    if latest_md.exists():
        doc = escape(latest_md.read_text(encoding="utf-8"))
        return f"<html><body><pre style='white-space:pre-wrap;line-height:1.5'>{doc}</pre></body></html>"
    latest = Path("reports/latest.html")
    if latest.exists():
        return latest.read_text(encoding="utf-8")
    return "<html><body><h1>No report yet</h1></body></html>"


@router.get("/meta/latest")
def report_latest_meta() -> dict:
    with SessionLocal() as db:
        repo = ReportRepository(db)
        run = repo.latest_run()
        if run is None:
            return {"status": "empty"}
        items = repo.list_items(run.run_id)
        return {
            "run_id": run.run_id,
            "report_date": infer_report_date(run.window_start, run.window_end),
            "window_start": run.window_start.isoformat(),
            "window_end": run.window_end.isoformat(),
            "status": run.status,
            "item_count": len(items),
        }


@router.get("/{date}", response_class=HTMLResponse)
def report_by_date(date: str) -> str:
    md_target = Path("reports") / f"{date}.md"
    if md_target.exists():
        doc = escape(md_target.read_text(encoding="utf-8"))
        return f"<html><body><pre style='white-space:pre-wrap;line-height:1.5'>{doc}</pre></body></html>"
    target = Path("reports") / f"{date}.html"
    if target.exists():
        return target.read_text(encoding="utf-8")
    raise HTTPException(status_code=404, detail="report not found")


@router.get("/cluster/{cluster_id}", response_class=HTMLResponse)
def cluster_detail(cluster_id: str) -> str:
    with SessionLocal() as db:
        docs = db.query(schemas.Document).filter(schemas.Document.cluster_id == cluster_id).all()
        if not docs:
            raise HTTPException(status_code=404, detail="cluster not found")

        rows = "".join(
            f"<li>{d.title_zh_cn or d.title_original} - {d.source_name}</li>" for d in docs
        )
        return (
            "<html><body>"
            f"<h1>Cluster {cluster_id}</h1>"
            "<ul>"
            f"{rows}"
            "</ul>"
            "</body></html>"
        )


@router.get("/article/{document_id}", response_class=HTMLResponse)
def article_detail(document_id: int):
    with SessionLocal() as db:
        doc = db.query(schemas.Document).filter(schemas.Document.id == document_id).one_or_none()
        if doc is None:
            raise HTTPException(status_code=404, detail="article not found")

        body = (
            db.query(schemas.DocumentBody)
            .filter(schemas.DocumentBody.document_id == document_id)
            .one_or_none()
        )
        zh_body = (body.body_zh_cn or "").strip() if body else ""
        original_body = (body.body_original or "").strip() if body else ""

        # Priority 1: Try to fetch complete raw_html from COS (Tencent Cloud backup)
        if doc.raw_object_key:
            secrets = ConfigLoader.load_secrets()
            cos_client = COSClient(secrets)
            bucket = secrets.get("tencent", {}).get("bucket", "")
            if bucket:
                raw_html = cos_client.get_object(bucket, doc.raw_object_key)
                if raw_html:
                    return raw_html  # Return complete original HTML without modification

        # Priority 2: Fall back to locally stored body content (if available)
        if zh_body or original_body:
            title = escape(doc.title_zh_cn or doc.title_original or "未命名")
            source_url = escape(doc.source_url or "")
            zh_title = "中文正文"
            original_title = "原文"
            if doc.bucket_type == "INTL_WEB":
                zh_title = "中文正文（在前）"
                original_title = "原文（在后）"

            zh_html = escape(zh_body) if zh_body else "（暂无中文正文）"
            original_html = escape(original_body) if original_body else "（暂无原文）"

            return (
                "<!DOCTYPE html>"
                "<html lang='zh-CN'><head><meta charset='UTF-8'>"
                "<meta name='viewport' content='width=device-width,initial-scale=1.0'>"
                f"<title>{title}</title>"
                "<style>"
                "body{margin:0;background:#f6f2e8;color:#1f1e1a;font-family:'Noto Serif SC','Source Han Serif SC',serif;}"
                ".wrap{max-width:960px;margin:20px auto;padding:20px;background:#fffaf1;border:1px solid #e4dbc8;border-radius:12px;}"
                "h1{margin:0 0 8px;font-size:28px;}"
                ".meta{color:#605a50;font-size:14px;margin-bottom:14px;}"
                ".sec{margin-top:16px;padding-top:12px;border-top:1px solid #e8decc;}"
                ".sec h2{margin:0 0 10px;font-size:20px;}"
                ".body{white-space:pre-wrap;line-height:1.75;font-size:16px;}"
                "a{color:#b13a1d;text-decoration:none;}a:hover{text-decoration:underline;}"
                "</style></head><body><main class='wrap'>"
                f"<h1>{title}</h1>"
                f"<div class='meta'>{escape(doc.source_name)} | {escape(doc.bucket_type)} | 存储位置: 本地缓存</div>"
                f"<section class='sec'><h2>{zh_title}</h2><div class='body'>{zh_html}</div></section>"
                f"<section class='sec'><h2>{original_title}</h2><div class='body'>{original_html}</div></section>"
                "</main></body></html>"
            )

        # Priority 3: No content available (neither COS nor local body)
        # → Show placeholder, DO NOT redirect to external source
        title = escape(doc.title_zh_cn or doc.title_original or "未命名")
        return (
            "<!DOCTYPE html>"
            "<html lang='zh-CN'><head><meta charset='UTF-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1.0'>"
            f"<title>{title}</title>"
            "<style>"
            "body{margin:0;background:#f6f2e8;color:#1f1e1a;font-family:'Noto Serif SC','Source Han Serif SC',serif;}"
            ".wrap{max-width:960px;margin:20px auto;padding:20px;background:#fffaf1;border:1px solid #e4dbc8;border-radius:12px;}"
            "h1{margin:0 0 8px;font-size:28px;}"
            ".meta{color:#605a50;font-size:14px;margin-bottom:14px;}"
            ".notice{color:#c23b22;font-size:16px;margin-top:20px;padding:16px;background:#f5e8e3;border-radius:8px;}"
            "</style></head><body><main class='wrap'>"
            f"<h1>{title}</h1>"
            f"<div class='meta'>{escape(doc.source_name)} | {escape(doc.bucket_type)}</div>"
            "<div class='notice'>⚠️ 原文已过期或未保存。系统不支持跳转外部源以确保用户隐私和安全。请查看其他相关新闻。</div>"
            "</main></body></html>"
        )
