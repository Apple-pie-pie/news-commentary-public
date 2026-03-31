from __future__ import annotations

import os
import traceback
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from loguru import logger

from app.api.admin_api import router as admin_router
from app.api.frontend_api import build_recent_coverage
from app.api.frontend_api import router as frontend_router
from app.api.mail_api import router as mail_router
from app.api.report_api import router as report_router
from app.services.full_pipeline_task_service import get_full_pipeline_task_service
from app.services.pipeline_service import PipelineService
from app.services.scheduler_service import SchedulerService
from app.storage.db import Base, engine
from app.utils.config_loader import load_yaml
from app.utils.logger import setup_logger
from app.utils.report_window import parse_report_date

setup_logger()
Base.metadata.create_all(bind=engine)

settings = load_yaml("config/settings.yaml")
sources = load_yaml("config/sources.yaml")
secrets = load_yaml("config/secrets.yaml")

pipeline = PipelineService(settings=settings, sources=sources, secrets=secrets)
scheduler_service = SchedulerService()
WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIST_DIR = WORKSPACE_ROOT / "frontend" / "dist"

app = FastAPI(title="News Hub", version="0.1.0")

frontend_allow_origins = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ALLOW_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=frontend_allow_origins,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(report_router)
app.include_router(frontend_router)
app.include_router(admin_router)
app.include_router(mail_router)

if (FRONTEND_DIST_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST_DIR / "assets"), name="frontend-assets")


def _manual_home_html() -> str:
    # Manual-first operation: keep a one-click trigger on homepage fallback and /ops.
    return """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>新闻早餐控制台</title>
    <style>
        :root {
            --bg: #f8f3e8;
            --panel: #fffaf2;
            --ink: #1f1e1a;
            --muted: #645f54;
            --line: #e6dcc8;
            --accent: #b23319;
            --accent-2: #2f6f4e;
        }
        body {
            margin: 0;
            min-height: 100vh;
            background: linear-gradient(140deg, #f4ebdb 0%, var(--bg) 50%, #efe4d1 100%);
            color: var(--ink);
            font-family: "Noto Serif SC", "Source Han Serif SC", serif;
            display: grid;
            place-items: center;
            padding: 20px;
        }
        .panel {
            width: min(760px, 100%);
            background: var(--panel);
            border: 1px solid var(--line);
            border-radius: 14px;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.08);
            padding: 22px;
        }
        h1 {
            margin: 0 0 8px;
            font-size: 28px;
        }
        .meta {
            color: var(--muted);
            margin-bottom: 18px;
            line-height: 1.6;
        }
        .actions {
            display: flex;
            gap: 10px;
            flex-wrap: wrap;
            margin-bottom: 14px;
        }
        .action-group {
            display: grid;
            gap: 12px;
            margin-bottom: 16px;
        }
        .field-row {
            display: flex;
            gap: 10px;
            flex-wrap: wrap;
            align-items: center;
        }
        .field-row input {
            border: 1px solid var(--line);
            border-radius: 10px;
            padding: 10px 12px;
            background: #fff;
            color: var(--ink);
            font: inherit;
        }
        button, a {
            border: 1px solid var(--line);
            border-radius: 999px;
            padding: 10px 16px;
            text-decoration: none;
            font-size: 15px;
            cursor: pointer;
        }
        button {
            background: var(--accent);
            color: #fff;
            border-color: transparent;
            font-weight: 700;
        }
        a {
            color: var(--accent-2);
            background: #f5f2ea;
        }
        pre {
            background: #f3ecdf;
            border: 1px solid var(--line);
            border-radius: 10px;
            padding: 10px;
            min-height: 96px;
            overflow: auto;
            white-space: pre-wrap;
            word-break: break-word;
            margin: 0;
        }
        .coverage {
            border: 1px solid var(--line);
            background: #f7efe1;
            border-radius: 12px;
            padding: 12px;
            margin-bottom: 14px;
            line-height: 1.6;
        }
        .coverage strong {
            color: var(--accent);
        }
        .pill-list {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            margin-top: 8px;
        }
        .pill {
            display: inline-flex;
            align-items: center;
            border-radius: 999px;
            padding: 4px 10px;
            background: #efe4d5;
            color: var(--muted);
            font-size: 13px;
        }
    </style>
</head>
<body>
    <main class="panel">
        <h1>新闻早餐（手动模式）</h1>
        <div class="meta">当前阶段默认手动收集。后台已保留后续可开启定时任务的能力。</div>
        <div id="coverage" class="coverage">正在检查最近 10 天的数据覆盖...</div>
        <div class="actions">
            <button id="run-btn">开始收集</button>
            <a href="/report/latest" target="_blank" rel="noopener noreferrer">查看最新报告</a>
            <a href="/admin/readiness" target="_blank" rel="noopener noreferrer">查看就绪状态</a>
        </div>
        <div class="action-group">
            <div class="field-row">
                <input id="run-date" type="date" />
                <button id="run-date-btn">生成指定日期新闻</button>
                <button id="run-missing-btn">一键补算近 10 天缺失日期</button>
            </div>
        </div>
        <pre id="result">等待执行...</pre>
    </main>
    <script>
        const btn = document.getElementById("run-btn");
        const runDateBtn = document.getElementById("run-date-btn");
        const runMissingBtn = document.getElementById("run-missing-btn");
        const runDateInput = document.getElementById("run-date");
        const result = document.getElementById("result");
        const coverage = document.getElementById("coverage");

        function setBusy(target, busy, text) {
            target.disabled = busy;
            if (text) {
                target.textContent = text;
            }
        }

        async function postJson(url) {
            const resp = await fetch(url, { method: "POST" });
            const payload = await resp.json().catch(() => ({}));
            if (!resp.ok) {
                throw new Error(typeof payload === "string" ? payload : JSON.stringify(payload, null, 2));
            }
            return payload;
        }

        async function refreshCoverage(selectedDate) {
            try {
                const query = selectedDate ? `?selected_date=${encodeURIComponent(selectedDate)}` : "";
                const resp = await fetch(`/api/frontend/coverage${query}`);
                const data = await resp.json();
                if (!resp.ok) {
                    throw new Error(typeof data === "string" ? data : JSON.stringify(data, null, 2));
                }

                if (data.selected_date) {
                    runDateInput.value = data.selected_date;
                }

                if (!data.has_gap) {
                    coverage.innerHTML = `<strong>最近 10 天数据完整</strong><div class="pill-list">${data.available_dates.map((item) => `<span class="pill">${item}</span>`).join("")}</div>`;
                    return;
                }

                coverage.innerHTML = `<strong>最近 10 天存在 ${data.missing_count} 个缺口</strong><div>缺失日期如下，可直接点击“一键补算近 10 天缺失日期”。</div><div class="pill-list">${data.missing_dates.map((item) => `<span class="pill">${item}</span>`).join("")}</div>`;
            } catch (err) {
                coverage.textContent = `覆盖检查失败: ${String(err)}`;
            }
        }

        btn.addEventListener("click", async () => {
            setBusy(btn, true, "收集中...");
            result.textContent = "正在触发 /admin/run-now ...";
            try {
                const data = await postJson("/admin/run-now");
                result.textContent = JSON.stringify(data, null, 2);
                await refreshCoverage(data.report_date || "");
            } catch (err) {
                result.textContent = "触发失败: " + String(err);
            } finally {
                setBusy(btn, false, "开始收集");
            }
        });

        runDateBtn.addEventListener("click", async () => {
            const targetDate = runDateInput.value;
            if (!targetDate) {
                result.textContent = "请先选择一个日期。";
                return;
            }

            setBusy(runDateBtn, true, "生成中...");
            result.textContent = `正在生成 ${targetDate} 的新闻...`;
            try {
                const data = await postJson(`/admin/run-now?date=${encodeURIComponent(targetDate)}`);
                result.textContent = JSON.stringify(data, null, 2);
                await refreshCoverage(data.report_date || targetDate);
            } catch (err) {
                result.textContent = "指定日期生成失败: " + String(err);
            } finally {
                setBusy(runDateBtn, false, "生成指定日期新闻");
            }
        });

        runMissingBtn.addEventListener("click", async () => {
            setBusy(runMissingBtn, true, "补算中...");
            result.textContent = "正在补算最近 10 天缺失日期...";
            try {
                const data = await postJson("/admin/run-missing?days=10");
                result.textContent = JSON.stringify(data, null, 2);
                await refreshCoverage(data.latest_completed_date || data.latest_available_date || runDateInput.value || "");
            } catch (err) {
                result.textContent = "补算失败: " + String(err);
            } finally {
                setBusy(runMissingBtn, false, "一键补算近 10 天缺失日期");
            }
        });

        refreshCoverage();
    </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    frontend_index = FRONTEND_DIST_DIR / "index.html"
    if frontend_index.exists():
        return frontend_index.read_text(encoding="utf-8")
    return _manual_home_html()


@app.get("/ops", response_class=HTMLResponse)
def ops_home() -> str:
    return _manual_home_html()


@app.post("/admin/run-now")
def run_now(date: str | None = Query(default=None)) -> dict:
    try:
        if date:
            parse_report_date(date)
        return pipeline.run_once(report_date=date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"error": f"invalid date: {exc}", "type": exc.__class__.__name__}) from exc
    except Exception as exc:
        # Expose concise error details for manual-first debugging.
        logger.exception("run-now failed")
        detail = {"error": str(exc), "type": exc.__class__.__name__, "traceback": traceback.format_exc()}
        raise HTTPException(status_code=500, detail=detail)


@app.post("/admin/run-missing")
def run_missing(days: int = Query(default=10, ge=1, le=30), anchor_date: str | None = Query(default=None)) -> dict:
    try:
        if anchor_date:
            parse_report_date(anchor_date)
        coverage = build_recent_coverage(days=days, anchor_date=anchor_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"error": f"invalid date: {exc}", "type": exc.__class__.__name__}) from exc

    missing_dates = sorted(coverage["missing_dates"])
    if not missing_dates:
        return {
            "status": "noop",
            "requested_dates": coverage["recent_dates"],
            "skipped_dates": coverage["available_dates"],
            "completed_dates": [],
            "failed_dates": [],
            "results": [],
            "latest_completed_date": None,
            "latest_available_date": coverage.get("latest_date"),
            "coverage": coverage,
        }

    completed_dates: list[str] = []
    failed_dates: list[dict] = []
    results: list[dict] = []

    for date_value in missing_dates:
        try:
            result = pipeline.run_once(report_date=date_value)
            completed_dates.append(date_value)
            results.append({"date": date_value, "status": "success", "result": result})
        except Exception as exc:
            logger.exception("run-missing failed for {}", date_value)
            failed_dates.append({"date": date_value, "error": str(exc), "type": exc.__class__.__name__})
            results.append({"date": date_value, "status": "failed", "error": str(exc), "type": exc.__class__.__name__})

    refreshed_coverage = build_recent_coverage(days=days, anchor_date=anchor_date, selected_date=completed_dates[-1] if completed_dates else None)
    status = "success"
    if completed_dates and failed_dates:
        status = "partial_success"
    elif failed_dates and not completed_dates:
        status = "failed"

    return {
        "status": status,
        "requested_dates": coverage["recent_dates"],
        "skipped_dates": coverage["available_dates"],
        "completed_dates": completed_dates,
        "failed_dates": failed_dates,
        "results": results,
        "latest_completed_date": completed_dates[-1] if completed_dates else None,
        "latest_available_date": refreshed_coverage.get("latest_date"),
        "coverage": refreshed_coverage,
    }


@app.on_event("startup")
def startup_event() -> None:
    scheduler_cfg = settings.get("scheduler", {})
    if not scheduler_cfg.get("enabled", False):
        return
    hour, minute = map(int, scheduler_cfg["daily_lock_window"].split(":"))
    scheduler_service.register_daily_job(pipeline.run_once, hour=hour, minute=minute)
    scheduler_service.start()


@app.on_event("shutdown")
def shutdown_event() -> None:
    get_full_pipeline_task_service().shutdown()
    scheduler_service.shutdown()
