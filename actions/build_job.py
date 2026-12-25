"""Build one Py2EXE Online job on a GitHub Actions Windows runner.

Runs inside the untrusted build job: no repository write token is available.
Inputs are fetched from the Worker using a callback secret, progress/logs are
streamed back to the Worker, and the finished artifact is written to
``actions-output/`` for the separate publish job.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.builder import BuildPipeline  # noqa: E402
from app.config import Settings  # noqa: E402
from app.errors import AppError  # noqa: E402
from app.models import BuildOptions, BuildRequest, DataFile  # noqa: E402

WORKER_URL = os.environ.get("WORKER_URL", "").rstrip("/")
CALLBACK_SECRET = os.environ.get("CALLBACK_SECRET", "")
JOB_ID = os.environ.get("JOB_ID", "")

# Do not leak workflow runtime tokens / callback secret into pip or PyInstaller subprocesses.
for _key in list(os.environ):
    if _key in {
        "CALLBACK_SECRET",
        "GITHUB_TOKEN",
        "GH_TOKEN",
        "ACTIONS_RUNTIME_TOKEN",
        "ACTIONS_ID_TOKEN_REQUEST_TOKEN",
        "ACTIONS_ID_TOKEN_REQUEST_URL",
        "GITHUB_ENV",
        "GITHUB_PATH",
        "GITHUB_OUTPUT",
        "GITHUB_STEP_SUMMARY",
    } or _key.startswith("INPUT_"):
        os.environ.pop(_key, None)


def worker_request(method: str, path: str, payload: dict[str, Any] | None = None, *, raw: bool = False, timeout: float = 30) -> Any:
    if not WORKER_URL or not CALLBACK_SECRET or not JOB_ID:
        raise RuntimeError("WORKER_URL, CALLBACK_SECRET and JOB_ID are required")
    url = f"{WORKER_URL}{path}"
    headers = {"X-Callback-Secret": CALLBACK_SECRET, "User-Agent": "onlinepy2exe-actions"}
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read()
        if raw:
            return body
        return json.loads(body.decode("utf-8")) if body else {}


def fetch_with_retry(path: str, *, raw: bool = False, attempts: int = 15) -> Any:
    """KV is eventually consistent across colos; retry briefly while it propagates."""
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            return worker_request("GET", path, raw=raw, timeout=30)
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code != 404 or attempt == attempts - 1:
                raise
        except Exception as exc:  # noqa: BLE001
            last_error = exc
        time.sleep(2)
    raise RuntimeError(f"failed to fetch {path}: {last_error}")


class RemoteHandle:
    def __init__(self, job_id: str) -> None:
        self._job_id = job_id
        self._lock = threading.Lock()
        self._logs: list[str] = []
        self._last_flush = time.monotonic()

    @property
    def job_id(self) -> str:
        return self._job_id

    def _send(self, payload: dict[str, Any]) -> None:
        try:
            worker_request("POST", f"/internal/jobs/{self._job_id}/update", payload, timeout=20)
        except Exception as exc:  # noqa: BLE001
            print(f"[worker] progress update failed: {exc}", file=sys.stderr)
        self._last_flush = time.monotonic()

    def _drain(self) -> list[str]:
        if not self._logs:
            return []
        batch = self._logs[:100]
        del self._logs[:100]
        return batch

    def _flush_locked(self) -> None:
        while self._logs:
            batch = self._drain()
            if batch:
                self._send({"logs": batch})

    def progress(self, stage: str, progress: int, message: str, level: str = "info") -> None:
        with self._lock:
            logs = self._drain()
            self._send(
                {
                    "status": "running",
                    "progress": {"stage": stage, "progress": progress, "message": message, "level": level},
                    "logs": logs,
                }
            )
            while self._logs:
                batch = self._drain()
                if batch:
                    self._send({"logs": batch})

    def log(self, line: str) -> None:
        text = (line or "").strip()
        if not text:
            return
        with self._lock:
            self._logs.append(text[:600])
            if len(self._logs) >= 15 or time.monotonic() - self._last_flush >= 0.8:
                self._flush_locked()

    def close(self) -> None:
        with self._lock:
            self._flush_locked()


def fail(handle: RemoteHandle | None, error: dict[str, Any]) -> None:
    if handle is not None:
        handle.close()
    try:
        worker_request("POST", f"/internal/jobs/{JOB_ID}/update", {"status": "failed", "error": error}, timeout=20)
    except Exception as exc:  # noqa: BLE001
        print(f"[worker] failed to report error: {exc}", file=sys.stderr)


def main() -> int:
    if not WORKER_URL or not CALLBACK_SECRET or not JOB_ID:
        print("WORKER_URL, CALLBACK_SECRET and JOB_ID are required", file=sys.stderr)
        return 2

    handle = RemoteHandle(JOB_ID)
    try:
        handle.progress("queue", 2, "Windows 构建节点已启动，正在获取任务…")
        job_input = fetch_with_retry(f"/internal/jobs/{JOB_ID}/input")

        icon_bytes = None
        icon_name = job_input.get("icon_name") or ""
        if icon_name:
            icon_bytes = fetch_with_retry(f"/internal/jobs/{JOB_ID}/icon", raw=True)

        data_items: list[DataFile] = []
        for index, meta in enumerate(job_input.get("data_files") or []):
            content = fetch_with_retry(f"/internal/jobs/{JOB_ID}/data/{index}", raw=True)
            data_items.append(
                DataFile(
                    filename=meta["filename"],
                    target_path=meta["target_path"],
                    content=content,
                )
            )

        options = BuildOptions.model_validate(job_input.get("options") or {})
        request = BuildRequest(
            code=job_input["code"],
            source_name=job_input["source_name"],
            options=options,
            icon=icon_bytes,
            icon_name=icon_name,
            data_files=data_items,
            client_ip="github-actions",
        )

        work_root = Path.cwd() / "actions-work" / JOB_ID
        shutil.rmtree(work_root, ignore_errors=True)
        work_root.mkdir(parents=True, exist_ok=True)
        settings = Settings(
            work_root=work_root,
            build_timeout_seconds=600,
            pip_timeout_seconds=300,
            max_artifact_bytes=512 * 1024 * 1024,
        )
        result = BuildPipeline(settings).run(request, handle)
        handle.close()
        handle.progress("publish", 96, "构建完成，正在上传可执行文件…")

        out_dir = Path.cwd() / "actions-output"
        shutil.rmtree(out_dir, ignore_errors=True)
        out_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = out_dir / result.filename
        shutil.copy2(result.artifact_path, artifact_path)
        metadata = {
            "filename": result.filename,
            "size": result.size,
            "sha256": result.sha256,
            "artifact_type": result.artifact_type,
            "platform": result.platform,
            "exe_name": result.exe_name,
            "onefile": result.onefile,
            "source_name": result.source_name,
            "dependencies": result.dependencies,
            "warnings": result.warnings,
            "notes": result.notes,
            "build_seconds": result.build_seconds,
        }
        (out_dir / "result.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[build] artifact ready: {artifact_path} ({result.size} bytes)")
        return 0
    except AppError as exc:
        fail(handle, exc.to_dict())
        print(f"[build] AppError: {exc.code}: {exc.message}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        detail = f"{type(exc).__name__}: {exc}"[:1200]
        fail(
            handle,
            {
                "code": "BUILD_FAILED",
                "message": "构建过程发生未预期错误",
                "hint": "请稍后重试；若问题持续出现，请查看构建日志或 GitHub Actions 运行记录。",
                "detail": detail,
            },
        )
        print(f"[build] unexpected error: {detail}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
