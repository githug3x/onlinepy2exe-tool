"""In-memory job queue with SSE event streaming and automatic cleanup."""

from __future__ import annotations

import json
import shutil
import threading
import time
import uuid
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterator

from .config import Settings
from .errors import AppError
from .models import BuildRequest

TERMINAL_STATUSES = {"succeeded", "failed"}
MAX_EVENTS = 600
MAX_LOGS = 160


def _now() -> float:
    return time.time()


def format_sse(event: dict[str, Any]) -> str:
    payload = json.dumps(event, ensure_ascii=False, separators=(",", ":"))
    return f"id: {event['seq']}\nevent: {event['type']}\ndata: {payload}\n\n"


@dataclass
class Job:
    id: str
    request: BuildRequest
    client_ip: str
    created_at: float
    status: str = "queued"
    stage: str = "queued"
    progress: int = 0
    message: str = "任务已进入队列，等待构建节点…"
    level: str = "info"
    started_at: float | None = None
    finished_at: float | None = None
    expires_at: float | None = None
    error: dict[str, Any] | None = None
    result: dict[str, Any] | None = None
    artifact_path: str | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    logs: deque[str] = field(default_factory=lambda: deque(maxlen=MAX_LOGS))
    seq: int = 0

    def public_snapshot(self, *, queue_position: int = 0) -> dict[str, Any]:
        return {
            "job_id": self.id,
            "status": self.status,
            "stage": self.stage,
            "progress": self.progress,
            "message": self.message,
            "level": self.level,
            "queue_position": queue_position,
            "source_name": self.request.source_name,
            "exe_name": self.request.options.exe_name,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "expires_at": self.expires_at,
            "error": self.error,
            "result": self.result,
            "logs": list(self.logs)[-120:],
        }


class JobHandle:
    """Narrow interface handed to the build pipeline."""

    def __init__(self, manager: "JobManager", job: Job) -> None:
        self._manager = manager
        self._job = job

    @property
    def job_id(self) -> str:
        return self._job.id

    def progress(self, stage: str, progress: int, message: str, level: str = "info") -> None:
        self._manager._set_progress(self._job, stage, progress, message, level)

    def log(self, line: str) -> None:
        self._manager._append_log(self._job, line)


class JobManager:
    def __init__(self, settings: Settings, runner: Callable[[BuildRequest, JobHandle], Any]) -> None:
        self.settings = settings
        self._runner = runner
        self._jobs: dict[str, Job] = {}
        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)
        self._rate: dict[str, deque[float]] = {}
        self._executor = ThreadPoolExecutor(
            max_workers=settings.max_concurrent_builds,
            thread_name_prefix="py2exe-build",
        )
        self._stop = threading.Event()
        self._cleaner: threading.Thread | None = None
        self._started = False

    # ---------------------------------------------------------------- lifecycle
    def start(self) -> None:
        with self._lock:
            if self._started:
                return
            self._started = True
        self.settings.work_root.mkdir(parents=True, exist_ok=True)
        self._purge_orphans()
        self._cleaner = threading.Thread(target=self._cleanup_loop, name="py2exe-cleaner", daemon=True)
        self._cleaner.start()

    def shutdown(self) -> None:
        self._stop.set()
        with self._cond:
            self._cond.notify_all()
        if self._cleaner is not None:
            self._cleaner.join(timeout=2)
        self._executor.shutdown(wait=False, cancel_futures=True)

    def _purge_orphans(self) -> None:
        try:
            children = list(self.settings.work_root.iterdir())
        except OSError:
            return
        for child in children:
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                try:
                    child.unlink()
                except OSError:
                    pass

    def _cleanup_loop(self) -> None:
        while not self._stop.wait(30):
            try:
                self.cleanup_expired()
            except Exception:
                pass

    def cleanup_expired(self) -> None:
        now = _now()
        with self._lock:
            self._cleanup_locked(now)

    def _cleanup_locked(self, now: float) -> None:
        expired_ids = [
            job_id
            for job_id, job in self._jobs.items()
            if job.expires_at is not None and job.expires_at <= now
        ]
        for job_id in expired_ids:
            self._jobs.pop(job_id, None)
            shutil.rmtree(self.settings.work_root / job_id, ignore_errors=True)
        # Prune stale rate-limit entries.
        window = self.settings.rate_limit_window_seconds
        for ip in list(self._rate.keys()):
            entries = self._rate[ip]
            while entries and now - entries[0] > window:
                entries.popleft()
            if not entries:
                self._rate.pop(ip, None)
        if expired_ids:
            self._cond.notify_all()

    # ------------------------------------------------------------------ submit
    def submit(self, request: BuildRequest) -> Job:
        now = _now()
        ip = request.client_ip or "unknown"
        with self._lock:
            self._cleanup_locked(now)
            # Rate limit per IP.
            window = self.settings.rate_limit_window_seconds
            entries = self._rate.setdefault(ip, deque())
            while entries and now - entries[0] > window:
                entries.popleft()
            if len(entries) >= self.settings.rate_limit_jobs:
                minutes = max(1, round(window / 60))
                raise AppError(
                    "RATE_LIMITED",
                    "提交过于频繁，请稍后再试",
                    hint=f"每个 IP 在 {minutes} 分钟内最多提交 {self.settings.rate_limit_jobs} 个转换任务。",
                    status_code=429,
                )
            active = sum(
                1
                for job in self._jobs.values()
                if job.client_ip == ip and job.status not in TERMINAL_STATUSES
            )
            if active >= self.settings.max_active_jobs_per_ip:
                raise AppError(
                    "TOO_MANY_ACTIVE_JOBS",
                    "您有正在进行的转换任务",
                    hint="请等待当前任务完成后再提交新的任务。",
                    status_code=429,
                )
            if len(self._jobs) >= self.settings.max_jobs:
                raise AppError(
                    "SERVER_BUSY",
                    "当前转换任务较多，请稍后重试",
                    hint="构建节点繁忙，请等待已有任务完成或稍后再试。",
                    status_code=429,
                )

            job_id = uuid.uuid4().hex
            job = Job(id=job_id, request=request, client_ip=ip, created_at=now)
            entries.append(now)
            self._jobs[job_id] = job
            self._append_event_locked(
                job,
                "progress",
                stage="queued",
                progress=0,
                message=job.message,
                level="info",
            )
            self._cond.notify_all()
        try:
            self._executor.submit(self._execute, job_id)
        except RuntimeError:
            with self._lock:
                self._jobs.pop(job_id, None)
            raise AppError("SERVER_BUSY", "构建节点正在关闭，请稍后重试", status_code=503)
        return job

    # ----------------------------------------------------------------- execute
    def _execute(self, job_id: str) -> None:
        with self._cond:
            job = self._jobs.get(job_id)
            if job is None or job.status != "queued":
                return
            job.status = "running"
            job.started_at = _now()
            job.stage = "starting"
            job.progress = max(job.progress, 1)
            job.message = "构建节点已接收任务，正在启动…"
            self._append_event_locked(
                job,
                "progress",
                stage=job.stage,
                progress=job.progress,
                message=job.message,
                level="info",
            )
            self._cond.notify_all()

        handle = JobHandle(self, job)
        try:
            result = self._runner(job.request, handle)
        except AppError as exc:
            self._finish_failure(job, exc.to_dict())
        except Exception as exc:  # defensive: never let the worker die silently
            error = AppError(
                "BUILD_FAILED",
                "构建过程中发生未预期的错误",
                hint="请稍后重试；若问题持续出现，请联系构建节点管理员。",
                detail=self._sanitize_detail(f"{type(exc).__name__}: {exc}"),
                status_code=500,
            )
            self._finish_failure(job, error.to_dict())
        else:
            self._finish_success(job, result)

    def _sanitize_detail(self, text: str) -> str:
        result = text
        for path in {str(self.settings.work_root), str(self.settings.work_root.resolve())}:
            result = result.replace(path, "<work>")
        return result[:2000]

    def _finish_success(self, job: Job, result: Any) -> None:
        now = _now()
        expires_at = now + self.settings.job_ttl_seconds
        with self._cond:
            public = result.to_public_dict(job.id, expires_at)
            job.status = "succeeded"
            job.stage = "done"
            job.progress = 100
            job.level = "success"
            job.message = "转换完成，可下载生成的文件"
            job.finished_at = now
            job.expires_at = expires_at
            job.result = public
            job.artifact_path = str(result.artifact_path)
            self._append_event_locked(job, "done", status="succeeded", result=public)
            self._cond.notify_all()

    def _finish_failure(self, job: Job, error: dict[str, Any]) -> None:
        now = _now()
        with self._cond:
            job.status = "failed"
            job.stage = "failed"
            job.level = "error"
            job.message = error.get("message") or "构建失败"
            job.error = error
            job.finished_at = now
            job.expires_at = now + self.settings.job_ttl_seconds
            self._append_event_locked(job, "done", status="failed", error=error)
            self._cond.notify_all()

    # -------------------------------------------------------------- job events
    def _append_event_locked(self, job: Job, event_type: str, **payload: Any) -> dict[str, Any]:
        job.seq += 1
        event: dict[str, Any] = {
            "seq": job.seq,
            "type": event_type,
            "timestamp": _now(),
            **payload,
        }
        job.events.append(event)
        if len(job.events) > MAX_EVENTS:
            excess = len(job.events) - MAX_EVENTS
            kept: list[dict[str, Any]] = []
            for item in job.events:
                if excess > 0 and item["type"] != "done":
                    excess -= 1
                    continue
                kept.append(item)
            job.events = kept
        return event

    def _set_progress(self, job: Job, stage: str, progress: int, message: str, level: str = "info") -> None:
        with self._cond:
            if job.status in TERMINAL_STATUSES:
                return
            clamped = max(0, min(100, int(progress)))
            new_progress = max(job.progress, clamped)
            if new_progress == job.progress and stage == job.stage and message == job.message:
                return
            job.stage = stage
            job.progress = new_progress
            job.message = message
            job.level = level
            self._append_event_locked(
                job,
                "progress",
                stage=stage,
                progress=new_progress,
                message=message,
                level=level,
            )
            self._cond.notify_all()

    def _append_log(self, job: Job, line: str) -> None:
        text = (line or "").strip()
        if not text:
            return
        text = text[:600]
        with self._cond:
            if job.status in TERMINAL_STATUSES:
                return
            job.logs.append(text)
            self._append_event_locked(job, "log", message=text, level="log")
            self._cond.notify_all()

    # ----------------------------------------------------------------- queries
    def _queue_position_locked(self, job: Job) -> int:
        if job.status != "queued":
            return 0
        position = 1
        for other in self._jobs.values():
            if other.id == job.id or other.status != "queued":
                continue
            if (other.created_at, other.id) < (job.created_at, job.id):
                position += 1
        return position

    def require_job(self, job_id: str) -> None:
        with self._lock:
            self._cleanup_locked(_now())
            if job_id not in self._jobs:
                raise AppError(
                    "JOB_NOT_FOUND",
                    "任务不存在或已过期",
                    hint="构建产物仅保留有限时间，请重新提交转换任务。",
                    status_code=404,
                )

    def snapshot(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            self._cleanup_locked(_now())
            job = self._jobs.get(job_id)
            if job is None:
                raise AppError(
                    "JOB_NOT_FOUND",
                    "任务不存在或已过期",
                    hint="构建产物仅保留有限时间，请重新提交转换任务。",
                    status_code=404,
                )
            return job.public_snapshot(queue_position=self._queue_position_locked(job))

    def get_download(self, job_id: str) -> tuple[Path, str, int]:
        with self._lock:
            self._cleanup_locked(_now())
            job = self._jobs.get(job_id)
            if job is None:
                raise AppError(
                    "JOB_NOT_FOUND",
                    "任务不存在或已过期",
                    hint="构建产物仅保留有限时间，请重新提交转换任务。",
                    status_code=404,
                )
            if job.status != "succeeded" or job.result is None or job.artifact_path is None:
                if job.status == "failed":
                    raise AppError("JOB_FAILED", "任务构建失败，没有可下载的产物", status_code=409)
                raise AppError(
                    "JOB_NOT_READY",
                    "任务尚未完成，暂时无法下载",
                    hint="请等待转换完成后再试。",
                    status_code=409,
                )
            path = Path(job.artifact_path)
            if not path.is_file():
                raise AppError(
                    "ARTIFACT_EXPIRED",
                    "下载文件已被清理",
                    hint="请重新提交转换任务。",
                    status_code=410,
                )
            return path, job.result["filename"], path.stat().st_size

    def delete_job(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise AppError("JOB_NOT_FOUND", "任务不存在或已过期", status_code=404)
            if job.status not in TERMINAL_STATUSES:
                raise AppError(
                    "JOB_ACTIVE",
                    "任务仍在进行中，暂时无法删除",
                    hint="请等待任务完成后再删除记录。",
                    status_code=409,
                )
            self._jobs.pop(job_id, None)
            shutil.rmtree(self.settings.work_root / job_id, ignore_errors=True)
            self._cond.notify_all()

    def stats(self) -> dict[str, int]:
        with self._lock:
            self._cleanup_locked(_now())
            running = sum(1 for job in self._jobs.values() if job.status == "running")
            queued = sum(1 for job in self._jobs.values() if job.status == "queued")
            return {"total": len(self._jobs), "running": running, "queued": queued}

    def stream(self, job_id: str, after: int = 0) -> Iterator[str]:
        last = max(0, int(after))
        while True:
            heartbeat = False
            pending: list[dict[str, Any]] = []
            terminal = False
            job_missing = False
            with self._cond:
                job = self._jobs.get(job_id)
                if job is None:
                    job_missing = True
                else:
                    pending = [event for event in job.events if event["seq"] > last]
                    terminal = job.status in TERMINAL_STATUSES
                    if not pending and not terminal:
                        self._cond.wait(timeout=15)
                        job = self._jobs.get(job_id)
                        if job is None:
                            job_missing = True
                        else:
                            pending = [event for event in job.events if event["seq"] > last]
                            terminal = job.status in TERMINAL_STATUSES
                            if not pending and not terminal:
                                heartbeat = True
                    has_done = any(event["type"] == "done" for event in pending)
                    if pending:
                        last = pending[-1]["seq"]

            if job_missing:
                error = AppError(
                    "JOB_NOT_FOUND",
                    "任务不存在或已过期",
                    hint="构建产物仅保留有限时间，请重新提交转换任务。",
                    status_code=404,
                ).to_dict()
                synthetic = {
                    "seq": last + 1,
                    "type": "done",
                    "timestamp": _now(),
                    "status": "failed",
                    "error": error,
                }
                yield format_sse(synthetic)
                return
            if pending:
                for event in pending:
                    yield format_sse(event)
                if has_done:
                    return
                continue
            if terminal:
                return
            if heartbeat:
                yield ": ping\n\n"
