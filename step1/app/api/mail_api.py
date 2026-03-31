from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr

from app.storage.db import SessionLocal
from app.storage import schemas

router = APIRouter(prefix="/mail", tags=["mail"])


class MailTargetCreate(BaseModel):
    email: EmailStr


class MailTargetUpdate(BaseModel):
    enabled: bool


@router.get("/targets")
def list_targets() -> dict:
    with SessionLocal() as db:
        rows = db.query(schemas.MailTarget).order_by(schemas.MailTarget.id.desc()).all()
        return {
            "items": [
                {
                    "id": x.id,
                    "email": x.email,
                    "enabled": x.enabled,
                    "created_at": x.created_at.isoformat(),
                }
                for x in rows
            ]
        }


@router.post("/targets")
def create_target(payload: MailTargetCreate) -> dict:
    with SessionLocal() as db:
        existed = db.query(schemas.MailTarget).filter(schemas.MailTarget.email == payload.email).one_or_none()
        if existed is not None:
            raise HTTPException(status_code=409, detail="email exists")
        row = schemas.MailTarget(email=payload.email, enabled=True)
        db.add(row)
        db.commit()
        return {"id": row.id, "email": row.email, "enabled": row.enabled}


@router.put("/targets/{target_id}")
def update_target(target_id: int, payload: MailTargetUpdate) -> dict:
    with SessionLocal() as db:
        row = db.query(schemas.MailTarget).filter(schemas.MailTarget.id == target_id).one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail="target not found")
        row.enabled = payload.enabled
        db.commit()
        return {"id": row.id, "email": row.email, "enabled": row.enabled}


@router.delete("/targets/{target_id}")
def delete_target(target_id: int) -> dict:
    with SessionLocal() as db:
        row = db.query(schemas.MailTarget).filter(schemas.MailTarget.id == target_id).one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail="target not found")
        db.delete(row)
        db.commit()
        return {"deleted": True}
