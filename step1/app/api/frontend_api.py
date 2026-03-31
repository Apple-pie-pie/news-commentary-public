from __future__ import annotations

import os
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

import requests
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import OperationalError

from app.storage import schemas
from app.storage.db import SessionLocal
from app.storage.repositories.report_repository import ReportRepository
from app.utils.config_loader import load_yaml
from app.utils.report_window import default_report_date, infer_report_date, parse_report_date, resolve_timezone_name

router = APIRouter(prefix="/api/frontend", tags=["frontend"])

WORKSPACE_ROOT = Path(__file__).resolve().parents[3]
STEP1_ROOT = WORKSPACE_ROOT / "step1"
ARTIFACTS_ROOT = WORKSPACE_ROOT / "step" / "artifacts"
LATEST_ARTIFACTS_DIR = ARTIFACTS_ROOT / "latest"


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    mode: str = Field(default="contextual")
    date: str | None = None
    article_ids: list[int | None] = Field(default_factory=list)
    messages: list[ChatMessage] = Field(default_factory=list)


def _normalize_article_ids(article_ids: list[int | None]) -> list[int]:
    return [article_id for article_id in article_ids if isinstance(article_id, int)]


def _read_env_file() -> None:
    env_path = WORKSPACE_ROOT / "step0" / "secrets.env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and (not os.getenv(key)):
            os.environ[key] = value


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.isoformat()


@lru_cache(maxsize=1)
def _configured_timezone_name() -> str:
    settings = load_yaml("config/settings.yaml")
    return resolve_timezone_name(settings.get("timezone"))


def _resolve_anchor_date(anchor_date: str | None = None) -> str:
    if anchor_date:
        return parse_report_date(anchor_date).isoformat()
    tz_name = _configured_timezone_name()
    return default_report_date(datetime.now(ZoneInfo(tz_name))).isoformat()


def _recent_business_dates(days: int, anchor_date: str | None = None) -> list[str]:
    target_date = parse_report_date(_resolve_anchor_date(anchor_date))
    return [(target_date - timedelta(days=offset)).isoformat() for offset in range(days)]


def _collect_date_candidates() -> set[str]:
    dates: set[str] = set()
    reports_dir = STEP1_ROOT / "reports"
    if reports_dir.exists():
        for path in reports_dir.glob("*.md"):
            if path.stem != "latest":
                dates.add(path.stem)

    for base_dir in [ARTIFACTS_ROOT, ARTIFACTS_ROOT / "archive"]:
        if not base_dir.exists():
            continue
        for child in base_dir.iterdir():
            if child.is_dir() and len(child.name) == 10 and child.name.count("-") == 2:
                dates.add(child.name)
    return dates


def _find_report_markdown(date_value: str, latest_date: str | None) -> Path | None:
    candidates = []
    if latest_date and date_value == latest_date:
        candidates.extend(
            [
                LATEST_ARTIFACTS_DIR / "final_analysis_report.md",
                WORKSPACE_ROOT / "step2" / "outputs" / "final_reports" / "latest.md",
            ]
        )

    candidates.extend(
        [
            ARTIFACTS_ROOT / date_value / "final_analysis_report.md",
            ARTIFACTS_ROOT / "archive" / date_value / "final_analysis_report.md",
            WORKSPACE_ROOT / "step2" / "outputs" / "final_reports" / f"{date_value}.md",
        ]
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _find_model_e_report(run_id: str | None, date_value: str, latest_date: str | None) -> Path | None:
    candidates: list[Path] = []
    final_dir = WORKSPACE_ROOT / "step2" / "outputs" / "final_reports"
    package_root = WORKSPACE_ROOT / "step2" / "最终成果"

    latest_package_dirs: list[Path] = []
    dated_package_dirs: list[Path] = []
    if package_root.exists():
        dated_root = package_root / date_value
        if dated_root.exists() and dated_root.is_dir():
            dated_package_dirs.extend(sorted([path for path in dated_root.iterdir() if path.is_dir()], reverse=True))
        if latest_date:
            latest_root = package_root / latest_date
            if latest_root.exists() and latest_root.is_dir():
                latest_package_dirs.extend(sorted([path for path in latest_root.iterdir() if path.is_dir()], reverse=True))

    if latest_date and date_value == latest_date:
        candidates.extend(
            [
                final_dir / "latest_readable.txt",
                final_dir / "latest.md",
            ]
        )
        for package_dir in latest_package_dirs:
            candidates.extend(
                [
                    package_dir / "latest_readable.txt",
                    package_dir / "latest.md",
                    package_dir / "final_report.md",
                    package_dir / "final_article_zh.md",
                ]
            )
    if run_id:
        candidates.extend(
            [
                final_dir / f"readable-{run_id}.txt",
                final_dir / f"document-{run_id}.md",
            ]
        )
        for package_dir in [*dated_package_dirs, *latest_package_dirs]:
            candidates.extend(
                [
                    package_dir / f"readable-{run_id}.txt",
                    package_dir / f"document-{run_id}.md",
                    package_dir / f"{run_id}.md",
                ]
            )
    candidates.extend(
        [
            final_dir / f"{date_value}.txt",
            final_dir / f"{date_value}.md",
            final_dir / f"document-{date_value}.md",
            final_dir / date_value / "final_report.md",
            final_dir / date_value / "latest_readable.txt",
            final_dir / date_value / "latest.md",
        ]
    )
    for package_dir in dated_package_dirs:
        candidates.extend(
            [
                package_dir / "latest_readable.txt",
                package_dir / "latest.md",
                package_dir / "final_report.md",
                package_dir / "final_article_zh.md",
            ]
        )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _find_news_digest(date_value: str, latest_date: str | None) -> Path | None:
    candidates = []
    if latest_date and date_value == latest_date:
        candidates.extend(
            [
                LATEST_ARTIFACTS_DIR / "news_digest.md",
                STEP1_ROOT / "reports" / "latest.md",
            ]
        )

    candidates.extend(
        [
            ARTIFACTS_ROOT / date_value / "news_digest.md",
            ARTIFACTS_ROOT / "archive" / date_value / "news_digest.md",
            STEP1_ROOT / "reports" / f"{date_value}.md",
        ]
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _find_image_dir(date_value: str, latest_date: str | None) -> Path | None:
    candidates = []
    if latest_date and date_value == latest_date:
        candidates.append(LATEST_ARTIFACTS_DIR / "images")

    candidates.extend(
        [
            ARTIFACTS_ROOT / date_value / "images",
            ARTIFACTS_ROOT / "archive" / date_value / "images",
        ]
    )
    for candidate in candidates:
        if candidate.exists() and candidate.is_dir():
            return candidate
    return None


def _image_items(date_value: str, latest_date: str | None) -> list[dict]:
    image_dir = _find_image_dir(date_value, latest_date)
    if image_dir is None:
        return []

    files: list[Path] = []
    for pattern in ["*.png", "*.jpg", "*.jpeg", "*.webp", "*.gif", "*.bmp"]:
        files.extend(sorted(image_dir.glob(pattern)))

    items = []
    for path in files[:2]:
        items.append(
            {
                "name": path.name,
                "url": f"/api/frontend/images/{date_value}/{quote(path.name)}",
            }
        )
    return items


def _article_detail_payload(document: schemas.Document, body: schemas.DocumentBody | None) -> dict:
    title = document.title_zh_cn or document.title_original or "未命名"
    zh_body = (body.body_zh_cn or "").strip() if body else ""
    original_body = (body.body_original or "").strip() if body else ""
    preview = (body.body_preview or "").strip() if body else ""
    return {
        "article_id": document.id,
        "title": title,
        "title_original": document.title_original,
        "summary": document.analysis_text_zh or preview,
        "body": zh_body or original_body or preview,
        "body_zh_cn": zh_body,
        "body_original": original_body,
        "body_preview": preview,
        "source": document.source_name,
        "category": document.bucket_type,
        "cluster_id": document.cluster_id,
        "importance_score": document.importance_score,
        "sentiment_score": document.sentiment_score,
        "publish_time": _iso(document.publish_time),
        "fetch_time": _iso(document.fetch_time),
        "source_url": document.source_url,
        "html_url": f"/report/article/{document.id}",
    }


def _pick_cluster_document_id(
    cluster: schemas.Cluster | None,
    cluster_member_ids: dict[str, list[int]],
) -> int | None:
    if cluster and cluster.representative_document_id:
        return cluster.representative_document_id
    member_ids = cluster_member_ids.get(cluster.cluster_id if cluster else "", [])
    return member_ids[0] if member_ids else None


def _build_fallback_article_detail(
    cluster_id: str,
    title: str,
    summary: str,
    category: str,
    source: str = "",
    importance_score: float = 0.0,
    sentiment_score: float = 0.0,
) -> dict:
    return {
        "article_id": None,
        "title": title or "未命名",
        "title_original": title or "未命名",
        "summary": summary,
        "body": summary or "当前聚合结果里没有可展示的原文正文。",
        "body_zh_cn": summary,
        "body_original": "",
        "body_preview": summary,
        "source": source,
        "category": category,
        "cluster_id": cluster_id,
        "importance_score": importance_score,
        "sentiment_score": sentiment_score,
        "publish_time": None,
        "fetch_time": None,
        "source_url": "",
        "html_url": "",
    }


def _build_report_payload(report_path: Path | None, run: schemas.ReportRun | None) -> dict:
    if report_path is None:
        return {
            "markdown": "",
            "source": None,
            "label": "深度分析终稿",
            "status": "pending" if run else "missing",
            "generated_from": None,
        }

    relative_source = str(report_path.relative_to(WORKSPACE_ROOT)).replace("\\", "/")
    generated_from = "step2_outputs"
    if report_path.is_relative_to(ARTIFACTS_ROOT):
        generated_from = "assembled_step2"
    elif report_path.is_relative_to(WORKSPACE_ROOT / "step2" / "最终成果"):
        generated_from = "step2_package"

    return {
        "markdown": report_path.read_text(encoding="utf-8"),
        "source": relative_source,
        "label": "模型 E 终稿" if "readable" in report_path.name else "深度分析终稿",
        "status": "ready",
        "generated_from": generated_from,
    }


def _fallback_cluster_detail_from_db(cluster_id: str, date: str | None = None) -> dict:
    with SessionLocal() as db:
        cluster = db.query(schemas.Cluster).filter(schemas.Cluster.cluster_id == cluster_id).one_or_none()
        if cluster is not None:
            summary = (cluster.digest_text or "").strip() or "当前聚合结果里没有可展示的原文正文。"
            return _build_fallback_article_detail(
                cluster_id=cluster_id,
                title=cluster_id,
                summary=summary,
                category="",
                source="聚合回退",
                importance_score=cluster.importance_score,
                sentiment_score=cluster.sentiment_score,
            )

        repo = ReportRepository(db)
        run, latest_date, _available_dates = _resolve_run(repo, date)
        target_date = date or latest_date
        if run and target_date:
            items = repo.list_items(run.run_id)
            target_item = next((item for item in items if item.cluster_id == cluster_id), None)
            if target_item is not None:
                return _build_fallback_article_detail(
                    cluster_id=cluster_id,
                    title=target_item.display_title,
                    summary=target_item.display_summary,
                    category=(target_item.bucket_type or "").strip(),
                )

    raise HTTPException(status_code=404, detail="article not found")


def _resolve_run(repo: ReportRepository, date_value: str | None) -> tuple[schemas.ReportRun | None, str | None, list[str]]:
    available_dates = sorted(set(repo.list_available_dates()) | _collect_date_candidates(), reverse=True)
    latest_run = repo.latest_run()
    latest_date = infer_report_date(latest_run.window_start, latest_run.window_end) if latest_run else (available_dates[0] if available_dates else None)

    target_date = date_value or latest_date
    if target_date is None:
        return None, None, []

    run = repo.run_by_date(target_date)
    return run, latest_date, available_dates


def build_recent_coverage(days: int = 10, anchor_date: str | None = None, selected_date: str | None = None) -> dict:
    normalized_days = min(max(int(days), 1), 30)
    resolved_anchor_date = _resolve_anchor_date(anchor_date)

    with SessionLocal() as db:
        repo = ReportRepository(db)
        try:
            _, latest_date, available_dates = _resolve_run(repo, selected_date)
        except OperationalError:
            latest_date = None
            available_dates = sorted(_collect_date_candidates(), reverse=True)

    recent_dates = _recent_business_dates(normalized_days, resolved_anchor_date)
    available_date_set = set(available_dates)
    covered_dates = [date_value for date_value in recent_dates if date_value in available_date_set]
    missing_dates = [date_value for date_value in recent_dates if date_value not in available_date_set]
    effective_selected_date = selected_date or latest_date or resolved_anchor_date

    return {
        "window_days": normalized_days,
        "anchor_date": resolved_anchor_date,
        "selected_date": effective_selected_date,
        "latest_date": latest_date,
        "recent_dates": recent_dates,
        "available_dates": covered_dates,
        "missing_dates": missing_dates,
        "covered_count": len(covered_dates),
        "missing_count": len(missing_dates),
        "has_gap": bool(missing_dates),
    }


def _daily_payload(date_value: str | None) -> dict:
    with SessionLocal() as db:
        repo = ReportRepository(db)
        try:
            run, latest_date, available_dates = _resolve_run(repo, date_value)
        except OperationalError:
            run, latest_date, available_dates = None, None, sorted(_collect_date_candidates(), reverse=True)
        target_date = date_value or latest_date
        if target_date is None:
            return {
                "date": None,
                "latest_date": None,
                "available_dates": [],
                "is_latest": False,
                "news_items": [],
                "images": [],
                "run": {
                    "run_id": None,
                    "report_date": None,
                    "window_start": None,
                    "window_end": None,
                    "status": "missing",
                },
                "report": {
                    "markdown": "",
                    "source": None,
                    "label": "深度分析终稿",
                    "status": "missing",
                    "generated_from": None,
                },
                "digest": {"markdown": "", "source": None},
            }

        try:
            items = repo.list_items(run.run_id) if run else []
        except OperationalError:
            items = []
        cluster_ids = [item.cluster_id for item in items if item.cluster_id]
        try:
            clusters = (
                db.query(schemas.Cluster)
                .filter(schemas.Cluster.cluster_id.in_(cluster_ids))
                .all()
                if cluster_ids
                else []
            )
        except OperationalError:
            clusters = []
        clusters_by_id = {cluster.cluster_id: cluster for cluster in clusters}

        try:
            cluster_members = (
                db.query(schemas.ClusterMember)
                .filter(schemas.ClusterMember.cluster_id.in_(cluster_ids))
                .order_by(schemas.ClusterMember.member_order.asc())
                .all()
                if cluster_ids
                else []
            )
        except OperationalError:
            cluster_members = []
        cluster_member_ids: dict[str, list[int]] = {}
        for member in cluster_members:
            cluster_member_ids.setdefault(member.cluster_id, []).append(member.document_id)

        document_ids: list[int] = []
        selected_document_ids: dict[str, int | None] = {}
        for cluster_id in cluster_ids:
            selected_document_id = _pick_cluster_document_id(clusters_by_id.get(cluster_id), cluster_member_ids)
            selected_document_ids[cluster_id] = selected_document_id
            if selected_document_id:
                document_ids.append(selected_document_id)
        try:
            documents = (
                db.query(schemas.Document)
                .filter(schemas.Document.id.in_(document_ids))
                .all()
                if document_ids
                else []
            )
        except OperationalError:
            documents = []
        documents_by_id = {document.id: document for document in documents}

        try:
            bodies = (
                db.query(schemas.DocumentBody)
                .filter(schemas.DocumentBody.document_id.in_(document_ids))
                .all()
                if document_ids
                else []
            )
        except OperationalError:
            bodies = []
        bodies_by_id = {body.document_id: body for body in bodies}

        news_items = []
        for item in items:
            cluster = clusters_by_id.get(item.cluster_id)
            selected_document_id = selected_document_ids.get(item.cluster_id)
            document = documents_by_id.get(selected_document_id) if selected_document_id else None
            body = bodies_by_id.get(document.id) if document else None
            article_id = document.id if document else None
            source_name = (document.source_name or "").strip() if document else ""
            category_name = (item.bucket_type or "").strip()
            news_items.append(
                {
                    "article_id": article_id,
                    "cluster_id": item.cluster_id,
                    "title": item.display_title,
                    "summary": item.display_summary,
                    "source": source_name,
                    "category": category_name,
                    "publish_time": _iso(document.publish_time) if document else None,
                    "importance_score": document.importance_score if document else cluster.importance_score if cluster else 0.0,
                    "sentiment_score": document.sentiment_score if document else cluster.sentiment_score if cluster else 0.0,
                    "cluster_size": cluster.cluster_size if cluster else 1,
                    "detail_url": (
                        f"/api/frontend/article-detail?cluster_id={quote(item.cluster_id, safe='')}"
                        f"&date={quote(target_date, safe='')}"
                        + (f"&article_id={article_id}" if article_id is not None else "")
                    ),
                    "preview": (body.body_preview or "").strip() if body else "",
                }
            )

        report_path = _find_model_e_report(run.run_id if run else None, target_date, latest_date) or _find_report_markdown(target_date, latest_date)
        digest_path = _find_news_digest(target_date, latest_date)
        return {
            "date": target_date,
            "latest_date": latest_date,
            "available_dates": available_dates,
            "is_latest": target_date == latest_date,
            "run": {
                "run_id": run.run_id if run else None,
                "report_date": infer_report_date(run.window_start, run.window_end) if run else target_date,
                "window_start": _iso(run.window_start) if run else None,
                "window_end": _iso(run.window_end) if run else None,
                "status": run.status if run else "missing",
            },
            "news_items": news_items,
            "images": _image_items(target_date, latest_date),
            "report": _build_report_payload(report_path, run),
            "digest": {
                "markdown": digest_path.read_text(encoding="utf-8") if digest_path else "",
                "source": str(digest_path.relative_to(WORKSPACE_ROOT)).replace("\\", "/") if digest_path else None,
            },
        }


def _build_context_snippet(payload: dict, article_ids: list[int | None]) -> str:
    report_markdown = str(payload.get("report", {}).get("markdown", "")).strip()
    selected_ids = set(_normalize_article_ids(article_ids))
    lines = [f"日期: {payload.get('date')}"]
    if report_markdown:
        lines.append("深度报告摘要：")
        lines.append(report_markdown[:6000])

    lines.append("当日新闻摘要：")
    for index, item in enumerate(payload.get("news_items", []), start=1):
        if selected_ids and item.get("article_id") not in selected_ids:
            continue
        title = item.get("title", "")
        summary = item.get("summary", "")
        lines.append(f"{index}. {title}")
        if summary:
            lines.append(summary[:600])
        if len(lines) >= 24:
            break
    return "\n".join(lines)


def _call_deepseek(messages: list[dict[str, str]]) -> str:
    _read_env_file()
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(status_code=500, detail="missing DEEPSEEK_API_KEY")

    api_base = os.getenv("DEEPSEEK_API_BASE", "https://api.deepseek.com/v1").strip().rstrip("/")
    model_name = os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip() or "deepseek-chat"
    try:
        response = requests.post(
            f"{api_base}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model_name,
                "messages": messages,
                "stream": False,
                "temperature": 0.5,
                "max_tokens": 2000,
            },
            timeout=(20, 180),
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"deepseek request failed: {type(exc).__name__}: {exc}") from exc

    content = str(response.json().get("choices", [{}])[0].get("message", {}).get("content", "")).strip()
    if not content:
        raise HTTPException(status_code=502, detail="deepseek returned empty content")
    return content.replace("<think>", "").replace("</think>", "").strip()


@router.get("/dates")
def frontend_dates() -> dict:
    with SessionLocal() as db:
        repo = ReportRepository(db)
        try:
            run, latest_date, available_dates = _resolve_run(repo, None)
        except OperationalError:
            run, latest_date, available_dates = None, None, sorted(_collect_date_candidates(), reverse=True)
        return {
            "latest_date": latest_date,
            "available_dates": available_dates,
            "latest_run_id": run.run_id if run else None,
        }


@router.get("/coverage")
def frontend_coverage(
    days: int = Query(default=10, ge=1, le=30),
    anchor_date: str | None = Query(default=None),
    selected_date: str | None = Query(default=None),
) -> dict:
    try:
        return build_recent_coverage(days=days, anchor_date=anchor_date, selected_date=selected_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"invalid date: {exc}") from exc


@router.get("/daily")
def frontend_daily(date: str | None = Query(default=None)) -> dict:
    return _daily_payload(date)


@router.get("/articles/{document_id}")
def frontend_article_detail(document_id: int) -> dict:
    with SessionLocal() as db:
        try:
            document = db.query(schemas.Document).filter(schemas.Document.id == document_id).one_or_none()
        except OperationalError as exc:
            raise HTTPException(status_code=503, detail=f"database unavailable: {exc}") from exc
        if document is None:
            raise HTTPException(status_code=404, detail="article not found")
        try:
            body = (
                db.query(schemas.DocumentBody)
                .filter(schemas.DocumentBody.document_id == document_id)
                .one_or_none()
            )
        except OperationalError:
            body = None
        return _article_detail_payload(document, body)


def _article_detail_by_cluster(cluster_id: str, date: str | None = None) -> dict:
    payload = _daily_payload(date)
    target_item = next((item for item in payload.get("news_items", []) if item.get("cluster_id") == cluster_id), None)
    if target_item is None:
        return _fallback_cluster_detail_from_db(cluster_id=cluster_id, date=date)

    article_id = target_item.get("article_id")
    if article_id:
        return frontend_article_detail(int(article_id))

    return _build_fallback_article_detail(
        cluster_id=cluster_id,
        title=str(target_item.get("title", "")),
        summary=str(target_item.get("summary") or target_item.get("preview") or ""),
        category=str(target_item.get("category", "")),
        source=str(target_item.get("source", "")),
        importance_score=float(target_item.get("importance_score") or 0.0),
        sentiment_score=float(target_item.get("sentiment_score") or 0.0),
    )


@router.get("/clusters/{cluster_id}/article")
def frontend_cluster_article_detail(cluster_id: str, date: str | None = Query(default=None)) -> dict:
    return _article_detail_by_cluster(cluster_id=cluster_id, date=date)


@router.get("/article-detail")
def frontend_article_detail_by_query(
    cluster_id: str | None = Query(default=None),
    article_id: int | None = Query(default=None),
    date: str | None = Query(default=None),
) -> dict:
    if article_id is not None:
        try:
            return frontend_article_detail(article_id)
        except HTTPException as exc:
            if exc.status_code != 404 or not cluster_id:
                raise
    if not cluster_id:
        raise HTTPException(status_code=400, detail="cluster_id is required when article_id is unavailable")
    return _article_detail_by_cluster(cluster_id=cluster_id, date=date)


@router.get("/images/{date_value}/{image_name}")
def frontend_image(date_value: str, image_name: str) -> FileResponse:
    with SessionLocal() as db:
        repo = ReportRepository(db)
        try:
            _, latest_date, _ = _resolve_run(repo, date_value)
        except OperationalError:
            latest_date = None

    image_dir = _find_image_dir(date_value, latest_date)
    if image_dir is None:
        raise HTTPException(status_code=404, detail="image directory not found")

    target = image_dir / Path(image_name).name
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="image not found")
    return FileResponse(target)


@router.post("/chat")
def frontend_chat(request: ChatRequest) -> dict:
    if not request.messages:
        raise HTTPException(status_code=400, detail="messages is required")

    mode = request.mode.strip().lower() or "contextual"
    messages = []
    if mode == "general":
        messages.append({"role": "system", "content": "你是一个简洁、专业的中文助手。"})
    else:
        payload = _daily_payload(request.date)
        context_text = _build_context_snippet(payload, _normalize_article_ids(request.article_ids))
        messages.append(
            {
                "role": "system",
                "content": (
                    "你是一个专业中文新闻研究助手。回答时优先基于用户当前选中的新闻日报与深度报告，"
                    "不要捏造不存在的事实。如果上下文不足，直接明确说明。\n\n"
                    f"当前上下文：\n{context_text}"
                ),
            }
        )

    for message in request.messages:
        role = message.role.strip().lower()
        if role not in {"system", "user", "assistant"}:
            continue
        messages.append({"role": role, "content": message.content})

    reply = _call_deepseek(messages)
    return {"reply": reply, "mode": mode}