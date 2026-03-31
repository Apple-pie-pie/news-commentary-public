from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from queue import Empty, Queue
import os
import subprocess
import sys
import threading
from typing import Any
from uuid import uuid4


BASE_STAGE_DEFINITIONS: list[tuple[str, str]] = [
    ("environment", "准备环境"),
    ("step1", "step1 抓取与归一化"),
    ("verify", "step2 结构校验"),
    ("step2", "step2 Agent 深度分析"),
    ("step3", "step3 图片生成"),
    ("assemble", "整理最终产物"),
]
OPTIONAL_STAGE_DEFINITIONS: dict[str, tuple[str, str]] = {
    "upload": ("upload", "上传 COS"),
    "email": ("email", "发送邮件"),
}
STAGE_LABELS = {key: label for key, label in [*BASE_STAGE_DEFINITIONS, *OPTIONAL_STAGE_DEFINITIONS.values()]}
LOG_LIMIT = 500
TASK_HISTORY_LIMIT = 12
STAGE_PREFIX = "[stage]"
COMMAND_PREFIX = "[cmd]"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class PipelineLogLine:
    index: int
    timestamp: str
    kind: str
    text: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "timestamp": self.timestamp,
            "kind": self.kind,
            "text": self.text,
        }


@dataclass
class PipelineTask:
    task_id: str
    requested_date: str | None
    upload_cos: bool
    send_email: bool
    enqueued_at: str = field(default_factory=_utc_now_iso)
    status: str = "queued"
    started_at: str | None = None
    finished_at: str | None = None
    current_stage: str | None = None
    current_stage_label: str | None = None
    error: str | None = None
    exit_code: int | None = None
    log_count: int = 0
    log_lines: deque[PipelineLogLine] = field(default_factory=lambda: deque(maxlen=LOG_LIMIT))

    def stage_keys(self) -> list[str]:
        keys = [key for key, _label in BASE_STAGE_DEFINITIONS]
        if self.upload_cos:
            keys.append("upload")
        if self.send_email:
            keys.append("email")
        return keys

    def stage_total(self) -> int:
        return len(self.stage_keys())

    def stage_index(self) -> int:
        if not self.current_stage:
            return 0
        try:
            return self.stage_keys().index(self.current_stage) + 1
        except ValueError:
            return 0

    def progress(self) -> float:
        if self.status == "succeeded":
            return 1.0
        total = self.stage_total()
        if total <= 0:
            return 0.0
        return self.stage_index() / total

    def add_log(self, text: str, kind: str) -> None:
        self.log_count += 1
        self.log_lines.append(
            PipelineLogLine(
                index=self.log_count,
                timestamp=_utc_now_iso(),
                kind=kind,
                text=text,
            )
        )

    def snapshot(self, queue_position: int | None = None) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "requested_date": self.requested_date,
            "upload_cos": self.upload_cos,
            "send_email": self.send_email,
            "status": self.status,
            "enqueued_at": self.enqueued_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "current_stage": self.current_stage,
            "current_stage_label": self.current_stage_label,
            "stage_index": self.stage_index(),
            "stage_total": self.stage_total(),
            "progress": self.progress(),
            "error": self.error,
            "exit_code": self.exit_code,
            "queue_position": queue_position,
            "log_count": self.log_count,
        }


class FullPipelineTaskService:
    def __init__(self) -> None:
        self.workspace_root = Path(__file__).resolve().parents[3]
        self.step_root = self.workspace_root / "step"
        self.script_path = self.step_root / "run_local_pipeline.py"
        self._tasks: dict[str, PipelineTask] = {}
        self._task_order: deque[str] = deque(maxlen=TASK_HISTORY_LIMIT)
        self._task_queue: Queue[str | None] = Queue()
        self._lock = threading.Lock()
        self._shutdown_event = threading.Event()
        self._current_task_id: str | None = None
        self._current_process: subprocess.Popen[str] | None = None
        self._worker = threading.Thread(target=self._worker_loop, name="full-pipeline-worker", daemon=True)
        self._worker.start()

    def enqueue_task(self, requested_date: str | None, upload_cos: bool, send_email: bool) -> dict[str, Any]:
        task = PipelineTask(
            task_id=uuid4().hex[:12],
            requested_date=requested_date or None,
            upload_cos=upload_cos,
            send_email=send_email,
        )
        with self._lock:
            self._tasks[task.task_id] = task
            self._task_order.append(task.task_id)
            self._prune_history_locked()
            queued_ahead = sum(1 for item in self._iter_queued_tasks_locked()) + (1 if self._current_task_id else 0)
        self._task_queue.put(task.task_id)
        return {
            "accepted": True,
            "task": task.snapshot(queue_position=queued_ahead if queued_ahead > 0 else None),
            "message": "任务已加入队列" if queued_ahead > 0 else "任务已开始执行",
        }

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            active_task = self._tasks.get(self._current_task_id) if self._current_task_id else None
            queued_tasks = [
                task.snapshot(queue_position=index + 1)
                for index, task in enumerate(self._iter_queued_tasks_locked())
            ]
            last_task = self._find_last_task_locked(exclude_task_id=self._current_task_id)
            return {
                "active_task": active_task.snapshot() if active_task else None,
                "queued_tasks": queued_tasks,
                "last_task": last_task.snapshot() if last_task else None,
                "worker_busy": active_task is not None,
                "queue_size": len(queued_tasks),
            }

    def get_logs(self, task_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            target = self._resolve_task_locked(task_id)
            if target is None:
                return {"task": None, "lines": []}
            return {
                "task": target.snapshot(),
                "lines": [line.to_dict() for line in target.log_lines],
            }

    def shutdown(self) -> None:
        if self._shutdown_event.is_set():
            return
        self._shutdown_event.set()
        self._terminate_current_process()
        self._task_queue.put(None)
        if self._worker.is_alive():
            self._worker.join(timeout=5)

    def _worker_loop(self) -> None:
        while not self._shutdown_event.is_set():
            try:
                task_id = self._task_queue.get(timeout=0.2)
            except Empty:
                continue

            if task_id is None:
                self._task_queue.task_done()
                break

            task = self._tasks.get(task_id)
            if task is None:
                self._task_queue.task_done()
                continue

            self._run_task(task)
            self._task_queue.task_done()

    def _run_task(self, task: PipelineTask) -> None:
        with self._lock:
            self._current_task_id = task.task_id
            task.status = "running"
            task.started_at = _utc_now_iso()
            task.add_log("完整流水线任务已启动", "info")

        command = [sys.executable, str(self.script_path)]
        if task.requested_date:
            command.extend(["--date", task.requested_date])
        if task.upload_cos:
            command.append("--upload-cos")
        if task.send_email:
            command.append("--send-email")

        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["PIPELINE_TRIGGER_SOURCE"] = "frontend"

        try:
            process = subprocess.Popen(
                command,
                cwd=str(self.step_root),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            with self._lock:
                self._current_process = process
                task.add_log(f"{COMMAND_PREFIX} {' '.join(command)}", "command")

            assert process.stdout is not None
            for raw_line in process.stdout:
                line = raw_line.rstrip()
                if not line:
                    continue
                self._handle_process_line(task, line)

            exit_code = process.wait()
            with self._lock:
                task.exit_code = exit_code
                task.finished_at = _utc_now_iso()
                if self._shutdown_event.is_set() and exit_code not in (0, None):
                    task.status = "failed"
                    task.error = task.error or "服务关闭时任务被中断"
                elif exit_code == 0:
                    task.status = "succeeded"
                else:
                    task.status = "failed"
                    if not task.error:
                        task.error = f"流水线退出码 {exit_code}"
                    task.add_log(task.error, "error")
        except Exception as exc:
            with self._lock:
                task.status = "failed"
                task.finished_at = _utc_now_iso()
                task.error = str(exc)
                task.add_log(str(exc), "error")
        finally:
            with self._lock:
                self._current_process = None
                self._current_task_id = None

    def _handle_process_line(self, task: PipelineTask, line: str) -> None:
        kind = self._classify_log_kind(line)
        if line.startswith(STAGE_PREFIX):
            stage_payload = line[len(STAGE_PREFIX) :].strip()
            stage_key, _, stage_label = stage_payload.partition("|")
            stage_key = stage_key.strip()
            stage_label = (stage_label or STAGE_LABELS.get(stage_key, stage_key)).strip()
            with self._lock:
                task.current_stage = stage_key or None
                task.current_stage_label = stage_label or None
                task.add_log(stage_label or stage_key, "stage")
            return

        with self._lock:
            if kind == "error":
                task.error = line
            task.add_log(line, kind)

    def _classify_log_kind(self, line: str) -> str:
        lowered = line.lower()
        if line.startswith(COMMAND_PREFIX):
            return "command"
        if line.startswith(STAGE_PREFIX):
            return "stage"
        if "traceback" in lowered or "error" in lowered or "exception" in lowered:
            return "error"
        return "info"

    def _terminate_current_process(self) -> None:
        with self._lock:
            process = self._current_process
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()

    def _iter_queued_tasks_locked(self) -> list[PipelineTask]:
        return [
            self._tasks[task_id]
            for task_id in self._task_order
            if task_id in self._tasks and self._tasks[task_id].status == "queued"
        ]

    def _find_last_task_locked(self, exclude_task_id: str | None = None) -> PipelineTask | None:
        for task_id in reversed(self._task_order):
            if task_id == exclude_task_id:
                continue
            task = self._tasks.get(task_id)
            if task is not None:
                return task
        return None

    def _resolve_task_locked(self, task_id: str | None) -> PipelineTask | None:
        if task_id:
            return self._tasks.get(task_id)
        if self._current_task_id:
            return self._tasks.get(self._current_task_id)
        return self._find_last_task_locked()

    def _prune_history_locked(self) -> None:
        while len(self._task_order) > TASK_HISTORY_LIMIT:
            stale_task_id = self._task_order.popleft()
            if stale_task_id == self._current_task_id:
                self._task_order.appendleft(stale_task_id)
                break
            stale_task = self._tasks.get(stale_task_id)
            if stale_task and stale_task.status == "queued":
                self._task_order.appendleft(stale_task_id)
                break
            self._tasks.pop(stale_task_id, None)


_service_instance: FullPipelineTaskService | None = None
_service_lock = threading.Lock()


def get_full_pipeline_task_service() -> FullPipelineTaskService:
    global _service_instance
    if _service_instance is not None:
        return _service_instance
    with _service_lock:
        if _service_instance is None:
            _service_instance = FullPipelineTaskService()
    return _service_instance