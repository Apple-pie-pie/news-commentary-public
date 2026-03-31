from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


DEFAULT_TIMEZONE = "Asia/Shanghai"


def resolve_timezone_name(raw_timezone: str | None) -> str:
    candidate = str(raw_timezone or DEFAULT_TIMEZONE).strip() or DEFAULT_TIMEZONE
    try:
        ZoneInfo(candidate)
        return candidate
    except Exception:
        return DEFAULT_TIMEZONE


def parse_report_date(date_value: str) -> date:
    return datetime.strptime(date_value, "%Y-%m-%d").date()


def default_report_date(reference_local: datetime | None = None) -> date:
    current = reference_local or datetime.now()
    return (current - timedelta(days=1)).date()


def build_report_window(
    raw_timezone: str | None,
    report_date: str | None = None,
    reference: datetime | None = None,
) -> tuple[str, datetime, datetime, str]:
    tz_name = resolve_timezone_name(raw_timezone)
    try:
        reference_local = reference.astimezone(ZoneInfo(tz_name)) if reference and reference.tzinfo else reference
        if reference_local is None:
            reference_local = datetime.now(ZoneInfo(tz_name))
    except Exception:
        tz_name = DEFAULT_TIMEZONE
        reference_local = datetime.now(ZoneInfo(tz_name))

    target_date = parse_report_date(report_date) if report_date else default_report_date(reference_local)
    window_start = datetime.combine(target_date, time.min)
    window_end = window_start + timedelta(days=1)
    return target_date.isoformat(), window_start, window_end, tz_name


def infer_report_date(window_start: datetime | None, window_end: datetime | None) -> str | None:
    if window_start is None and window_end is None:
        return None
    if window_start is None:
        return window_end.date().isoformat() if window_end else None
    if window_end is None:
        return window_start.date().isoformat()

    duration = window_end - window_start
    if window_end.time() == time.min and duration >= timedelta(hours=23):
        return window_start.date().isoformat()
    return window_end.date().isoformat()