from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel
import yaml

from app.services.full_pipeline_task_service import get_full_pipeline_task_service
from app.services.readiness_service import evaluate_readiness
from app.utils.config_loader import load_yaml

router = APIRouter(prefix="/admin", tags=["admin"])


class LoginPayload(BaseModel):
    username: str
    password: str


class FullPipelineTaskPayload(BaseModel):
    date: str | None = None
    upload_cos: bool = False
    send_email: bool = False


@router.post("/login")
def admin_login(payload: LoginPayload) -> dict:
    secrets = load_yaml("config/secrets.yaml")
    admin = secrets.get("admin", {})
    ok = payload.username == admin.get("username") and payload.password == admin.get("password")
    return {"ok": ok}


@router.get("/settings")
def get_settings() -> dict:
    return load_yaml("config/settings.yaml")


@router.post("/settings")
def update_settings(payload: dict) -> dict:
    Path("config/settings.yaml").write_text(yaml.safe_dump(payload, allow_unicode=True), encoding="utf-8")
    return {"ok": True}


@router.get("/sources")
def get_sources() -> dict:
    return load_yaml("config/sources.yaml")


@router.post("/sources")
def update_sources(payload: dict) -> dict:
    Path("config/sources.yaml").write_text(yaml.safe_dump(payload, allow_unicode=True), encoding="utf-8")
    return {"ok": True}


@router.get("/jobs")
def jobs() -> dict:
    latest = Path("data/logs/app.log")
    last_line = ""
    if latest.exists():
        lines = latest.read_text(encoding="utf-8", errors="ignore").splitlines()
        if lines:
            last_line = lines[-1]
    return {"status": "ok", "last_log": last_line}


@router.get("/logs")
def logs() -> dict:
    path = Path("data/logs/app.log")
    if not path.exists():
        return {"lines": []}
    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    return {"lines": lines[-200:]}


@router.get("/readiness")
def readiness() -> dict:
    settings = load_yaml("config/settings.yaml")
    secrets = load_yaml("config/secrets.yaml")
    sources = load_yaml("config/sources.yaml")
    return evaluate_readiness(settings=settings, secrets=secrets, sources=sources)


@router.post("/full-pipeline/tasks")
def enqueue_full_pipeline_task(payload: FullPipelineTaskPayload) -> dict:
    service = get_full_pipeline_task_service()
    return service.enqueue_task(
        requested_date=payload.date,
        upload_cos=payload.upload_cos,
        send_email=payload.send_email,
    )


@router.get("/full-pipeline/tasks/status")
def full_pipeline_status() -> dict:
    service = get_full_pipeline_task_service()
    return service.get_status()


@router.get("/full-pipeline/tasks/logs")
def full_pipeline_logs(task_id: str | None = None) -> dict:
    service = get_full_pipeline_task_service()
    return service.get_logs(task_id=task_id)
