from __future__ import annotations

from sqlalchemy.orm import Session

from app.storage import schemas
from app.utils.report_window import infer_report_date


class ReportRepository:
    def __init__(self, db: Session):
        self.db = db

    def upsert_run(self, run: schemas.ReportRun) -> None:
        self.db.merge(run)

    def replace_items(self, run_id: str, items: list[dict]) -> None:
        self.db.query(schemas.ReportItem).filter(schemas.ReportItem.run_id == run_id).delete()
        for raw in items:
            self.db.add(schemas.ReportItem(run_id=run_id, **raw))

    def latest_run(self) -> schemas.ReportRun | None:
        return (
            self.db.query(schemas.ReportRun)
            .order_by(schemas.ReportRun.started_at.desc())
            .limit(1)
            .one_or_none()
        )

    def list_available_dates(self) -> list[str]:
        runs = (
            self.db.query(schemas.ReportRun)
            .order_by(schemas.ReportRun.started_at.desc())
            .all()
        )
        dates: list[str] = []
        seen: set[str] = set()
        for run in runs:
            report_date = infer_report_date(run.window_start, run.window_end)
            if not report_date or report_date in seen:
                continue
            seen.add(report_date)
            dates.append(report_date)
        return dates

    def run_by_date(self, date_value: str) -> schemas.ReportRun | None:
        runs = (
            self.db.query(schemas.ReportRun)
            .order_by(schemas.ReportRun.started_at.desc())
            .all()
        )
        for run in runs:
            if infer_report_date(run.window_start, run.window_end) == date_value:
                return run
        return None

    def list_items(self, run_id: str) -> list[schemas.ReportItem]:
        return (
            self.db.query(schemas.ReportItem)
            .filter(schemas.ReportItem.run_id == run_id)
            .order_by(schemas.ReportItem.display_order.asc())
            .all()
        )
