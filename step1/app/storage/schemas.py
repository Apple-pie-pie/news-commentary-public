from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.storage.db import Base


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bucket_type: Mapped[str] = mapped_column(String(16), index=True)
    source_name: Mapped[str] = mapped_column(String(64), index=True)
    source_doc_id: Mapped[str] = mapped_column(String(255), index=True)
    source_url: Mapped[str] = mapped_column(String(1024), default="")
    title_original: Mapped[str] = mapped_column(String(1024), default="")
    title_zh_cn: Mapped[str] = mapped_column(String(1024), default="")
    language_code: Mapped[str] = mapped_column(String(16), default="unknown")
    publish_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    fetch_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    analysis_text_zh: Mapped[str] = mapped_column(Text, default="")
    cluster_id: Mapped[str] = mapped_column(String(64), default="")
    is_representative: Mapped[bool] = mapped_column(Boolean, default=False)
    importance_score: Mapped[float] = mapped_column(Float, default=0.0)
    sentiment_score: Mapped[float] = mapped_column(Float, default=50.0)
    status: Mapped[str] = mapped_column(String(32), default="active")
    raw_object_key: Mapped[str] = mapped_column(String(1024), default="")
    cache_expire_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    normalized_text_hash: Mapped[str] = mapped_column(String(64), default="", index=True)


class DocumentBody(Base):
    __tablename__ = "document_bodies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), unique=True, index=True)
    body_original: Mapped[str] = mapped_column(Text, default="")
    body_zh_cn: Mapped[str] = mapped_column(Text, default="")
    body_preview: Mapped[str] = mapped_column(Text, default="")
    is_persisted: Mapped[bool] = mapped_column(Boolean, default=False)
    storage_mode: Mapped[str] = mapped_column(String(32), default="preview")


class Cluster(Base):
    __tablename__ = "clusters"

    cluster_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    bucket_type: Mapped[str] = mapped_column(String(16), index=True)
    representative_document_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cluster_size: Mapped[int] = mapped_column(Integer, default=1)
    digest_text: Mapped[str] = mapped_column(Text, default="")
    importance_score: Mapped[float] = mapped_column(Float, default=0.0)
    sentiment_score: Mapped[float] = mapped_column(Float, default=50.0)
    rank_score: Mapped[float] = mapped_column(Float, default=0.0)


class ClusterMember(Base):
    __tablename__ = "cluster_members"
    __table_args__ = (UniqueConstraint("cluster_id", "document_id", name="uq_cluster_document"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cluster_id: Mapped[str] = mapped_column(String(64), index=True)
    document_id: Mapped[int] = mapped_column(Integer, index=True)
    member_order: Mapped[int] = mapped_column(Integer, default=0)


class ReportRun(Base):
    __tablename__ = "report_runs"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime)
    window_end: Mapped[datetime] = mapped_column(DateTime)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="running")


class ReportItem(Base):
    __tablename__ = "report_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(64), index=True)
    bucket_type: Mapped[str] = mapped_column(String(16), index=True)
    cluster_id: Mapped[str] = mapped_column(String(64), index=True)
    display_title: Mapped[str] = mapped_column(String(1024), default="")
    display_summary: Mapped[str] = mapped_column(Text, default="")
    display_order: Mapped[int] = mapped_column(Integer, default=0)


class MailTarget(Base):
    __tablename__ = "mail_targets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SyncState(Base):
    __tablename__ = "sync_state"
    __table_args__ = (UniqueConstraint("source_name", "state_key", name="uq_sync_state"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_name: Mapped[str] = mapped_column(String(64), index=True)
    state_key: Mapped[str] = mapped_column(String(64), index=True)
    state_value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
