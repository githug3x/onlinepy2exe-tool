from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.builder import BuildResult, platform_name
from app.config import Settings
from app.errors import AppError
from app.main import create_app
from test_security import make_ico


class FakeRunner:
    """Thread-safe stand-in for the real PyInstaller pipeline."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.release = threading.Event()
        self.release.set()
        self.started = threading.Event()
        self.fail_with: AppError | None = None
        self.requests: list = []

    def __call__(self, request, handle):
        self.requests.append(request)
        self.started.set()
        handle.progress("validate", 10, "正在校验（模拟）")
        handle.log("[fake] build started")
        self.release.wait(timeout=10)
        if self.fail_with is not None:
            raise self.fail_with
        job_dir = self.settings.work_root / handle.job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        suffix = ".exe" if os.name == "nt" else ""
        artifact = job_dir / f"{request.options.exe_name}{suffix}"
        payload = b"MZ-fake-executable-payload"
        artifact.write_bytes(payload)
        handle.log("[fake] artifact written")
        handle.progress("done", 100, "模拟构建完成")
        return BuildResult(
            artifact_path=artifact,
            filename=artifact.name,
            size=len(payload),
            sha256=hashlib.sha256(payload).hexdigest(),
            artifact_type="exe" if os.name == "nt" else "binary",
            platform=platform_name(),
            exe_name=request.options.exe_name,
            onefile=request.options.onefile,
            source_name=request.source_name,
            dependencies=[{"module": "requests", "package": "requests", "action": "installed"}],
            warnings=["demo warning"],
            notes=[],
            build_seconds=0.01,
        )


def make_settings(tmp_path: Path, **overrides) -> Settings:
    base = Settings(
        work_root=tmp_path / "work",
        frontend_dir=tmp_path / "frontend",
        rate_limit_jobs=100,
        max_active_jobs_per_ip=2,
        job_ttl_seconds=3600,
    )
    return replace(base, **overrides) if overrides else base


@pytest.fixture()
def app_env(tmp_path: Path):
    settings = make_settings(tmp_path)
    app = create_app(settings)
    runner = FakeRunner(settings)
    app.state.manager._runner = runner
    with TestClient(app) as client:
        yield client, runner, settings, app


def parse_error(response) -> dict:
    body = response.json()
    assert "error" in body, body
    return body["error"]


def wait_terminal(client: TestClient, job_id: str, timeout: float = 5.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        snapshot = client.get(f"/api/jobs/{job_id}").json()
        if snapshot["status"] in {"succeeded", "failed"}:
            return snapshot
        time.sleep(0.02)
    raise AssertionError(f"job {job_id} did not finish in {timeout}s")


def read_sse(client: TestClient, job_id: str, after: int = 0, headers: dict | None = None) -> list[dict]:
    events: list[dict] = []
    with client.stream("GET", f"/api/jobs/{job_id}/events?after={after}", headers=headers or {}) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        for line in response.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


def submit_code(client: TestClient, code: str = "print('hello')\n", filename: str = "hello.py", **options):
    return client.post(
        "/api/jobs",
        data={"code": code, "filename": filename, "options": json.dumps(options)},
    )


# --------------------------------------------------------------------- health
def test_health_reports_capabilities(app_env):
    client, _runner, settings, _app = app_env
    response = client.get("/api/health", headers={"Origin": "https://example.github.io"})
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "*"
    body = response.json()
    assert body["status"] == "ok"
    assert body["platform"] == platform_name()
    assert body["limits"]["max_code_bytes"] == settings.max_code_bytes
    assert body["limits"]["max_artifact_bytes"] == settings.max_artifact_bytes
    assert "pyinstaller_ready" in body


def test_libraries_catalogue(app_env):
    client, *_ = app_env
    body = client.get("/api/libraries").json()
    packages = {item["package"] for item in body["libraries"]}
    assert {"Pillow", "requests", "customtkinter", "scikit-learn", "pywin32"}.issubset(packages)
    ctk = next(item for item in body["libraries"] if item["package"] == "customtkinter")
    assert ctk["auto_collect"] is True


# --------------------------------------------------------------- input errors
def test_syntax_error_is_rejected_immediately(app_env):
    client, runner, *_ = app_env
    response = submit_code(client, "def broken(:\n    pass\n")
    assert response.status_code == 400
    error = parse_error(response)
    assert error["code"] == "SYNTAX_ERROR"
    assert error["line"] == 1
    assert "第 1 行" in error["message"]
    assert error["source_line"] == "def broken(:"
    assert runner.requests == []


def test_empty_code_rejected(app_env):
    client, *_ = app_env
    response = submit_code(client, "   \n")
    assert response.status_code == 400
    assert parse_error(response)["code"] == "INVALID_INPUT"


def test_code_too_large_rejected(app_env):
    client, _runner, settings, *_ = app_env
    big = "x = 1\n" * (settings.max_code_bytes // 5)
    response = submit_code(client, big)
    assert response.status_code == 413
    assert parse_error(response)["code"] == "CODE_TOO_LARGE"


def test_invalid_options_json(app_env):
    client, *_ = app_env
    response = client.post("/api/jobs", data={"code": "print(1)", "options": "{not-json"})
    assert response.status_code == 400
    assert parse_error(response)["code"] == "INVALID_OPTIONS"


def test_unknown_option_rejected(app_env):
    client, *_ = app_env
    response = submit_code(client, "print(1)\n", exe_name="demo", evil_flag=True)
    assert response.status_code == 422
    error = parse_error(response)
    assert error["code"] == "INVALID_OPTIONS"
    assert "evil_flag" in error["message"]


def test_invalid_optimize_level_rejected(app_env):
    client, *_ = app_env
    response = submit_code(client, "print(1)\n", optimize=9)
    assert response.status_code == 422
    assert parse_error(response)["code"] == "INVALID_OPTIONS"


def test_unsafe_package_spec_rejected(app_env):
    client, *_ = app_env
    response = submit_code(client, "print(1)\n", extra_packages=["git+https://example.com/x.git"])
    assert response.status_code == 400
    assert parse_error(response)["code"] == "INVALID_OPTIONS"


def test_invalid_hidden_import_rejected(app_env):
    client, *_ = app_env
    response = submit_code(client, "print(1)\n", hidden_imports=["os; echo hi"])
    assert response.status_code == 400
    assert parse_error(response)["code"] == "INVALID_OPTIONS"


def test_invalid_version_rejected(app_env):
    client, *_ = app_env
    response = submit_code(client, "print(1)\n", version_info={"file_version": "v1"})
    assert response.status_code == 400
    assert parse_error(response)["code"] == "INVALID_OPTIONS"


def test_unsupported_upload_extension(app_env):
    client, *_ = app_env
    response = client.post(
        "/api/jobs",
        files={"source_file": ("notes.txt", b"print(1)", "text/plain")},
    )
    assert response.status_code == 400
    assert parse_error(response)["code"] == "UNSUPPORTED_FILE"


# -------------------------------------------------------------- success flow
def test_submit_stream_download_delete(app_env):
    client, runner, *_ = app_env
    response = submit_code(client, "print('hello')\n", "hello.py", exe_name="hello-world", console=True)
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    assert response.json()["stream_url"] == f"/api/jobs/{job_id}/events"

    events = read_sse(client, job_id)
    assert events[0]["type"] == "progress"
    assert any(event["type"] == "log" and "[fake]" in event["message"] for event in events)
    done = events[-1]
    assert done["type"] == "done"
    assert done["status"] == "succeeded"
    result = done["result"]
    expected_name = "hello-world.exe" if os.name == "nt" else "hello-world"
    assert result["filename"] == expected_name
    assert result["size"] == len(b"MZ-fake-executable-payload")
    assert result["sha256"] == hashlib.sha256(b"MZ-fake-executable-payload").hexdigest()
    assert result["dependencies"][0]["package"] == "requests"
    assert result["download_url"] == f"/api/jobs/{job_id}/download"
    assert result["expires_at"] > time.time()

    snapshot = client.get(f"/api/jobs/{job_id}").json()
    assert snapshot["status"] == "succeeded"
    assert snapshot["progress"] == 100
    assert snapshot["result"]["filename"] == expected_name
    assert any("[fake] artifact written" in line for line in snapshot["logs"])
    assert "code" not in snapshot  # never echo source code back

    download = client.get(f"/api/jobs/{job_id}/download")
    assert download.status_code == 200
    assert download.content == b"MZ-fake-executable-payload"
    assert "attachment" in download.headers["content-disposition"]
    assert expected_name in download.headers["content-disposition"]

    deleted = client.delete(f"/api/jobs/{job_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/jobs/{job_id}").status_code == 404
    assert client.get(f"/api/jobs/{job_id}/download").status_code == 404


def test_sse_cursor_replays_only_newer_events(app_env):
    client, *_ = app_env
    job_id = submit_code(client).json()["job_id"]
    events = read_sse(client, job_id)
    assert len(events) >= 2
    first_seq = events[0]["seq"]
    # Reconnecting after the first event must not resend it, and must still end cleanly.
    later = read_sse(client, job_id, after=first_seq)
    assert all(event["seq"] > first_seq for event in later)
    assert later[-1]["type"] == "done"


def test_sse_last_event_id_header(app_env):
    client, *_ = app_env
    job_id = submit_code(client).json()["job_id"]
    events = read_sse(client, job_id)
    done_seq = events[-1]["seq"]
    tail = read_sse(client, job_id, after=0, headers={"Last-Event-ID": str(done_seq)})
    assert tail == []


def test_events_unknown_job_returns_404(app_env):
    client, *_ = app_env
    assert client.get("/api/jobs/does-not-exist/events").status_code == 404
    assert client.get("/api/jobs/does-not-exist").status_code == 404
    assert client.get("/api/jobs/does-not-exist/download").status_code == 404


# -------------------------------------------------------------------- failure
def test_failed_job_streams_error_and_blocks_download(app_env):
    client, runner, *_ = app_env
    runner.fail_with = AppError(
        "MISSING_DEPENDENCY",
        "缺少依赖模块：foo",
        hint="请添加 foo",
        detail="traceback ...",
    )
    job_id = submit_code(client).json()["job_id"]
    events = read_sse(client, job_id)
    done = events[-1]
    assert done["status"] == "failed"
    assert done["error"]["code"] == "MISSING_DEPENDENCY"
    assert done["error"]["message"] == "缺少依赖模块：foo"
    assert "请添加 foo" in done["error"]["hint"]

    snapshot = client.get(f"/api/jobs/{job_id}").json()
    assert snapshot["status"] == "failed"
    assert snapshot["error"]["code"] == "MISSING_DEPENDENCY"
    assert snapshot["result"] is None

    download = client.get(f"/api/jobs/{job_id}/download")
    assert download.status_code == 409
    assert parse_error(download)["code"] == "JOB_FAILED"

    assert client.delete(f"/api/jobs/{job_id}").status_code == 204


# ------------------------------------------------------- uploads / custom form
def test_upload_source_icon_and_data_files(app_env):
    client, runner, *_ = app_env
    ico = make_ico()
    files = [
        ("source_file", ("my script.py", b"import requests\nprint('uploaded')\n", "text/x-python")),
        ("icon", ("app.ico", ico, "image/x-icon")),
        ("data_files", ("config.json", b'{"answer": 42}', "application/json")),
        ("data_files", ("logo.bin", b"\x01\x02\x03", "application/octet-stream")),
    ]
    data = {
        "options": json.dumps(
            {
                "exe_name": "my-app",
                "onefile": False,
                "console": False,
                "uac_admin": True,
                "extra_packages": ["requests==2.32.3"],
                "hidden_imports": ["pkg.sub"],
                "collect_all": ["customtkinter"],
                "version_info": {"file_version": "1.2.3", "company": "Acme"},
            }
        ),
        "data_paths": json.dumps(["config.json", "assets/logo.bin"]),
    }
    response = client.post("/api/jobs", data=data, files=files)
    assert response.status_code == 202, response.text
    job_id = response.json()["job_id"]
    snapshot = wait_terminal(client, job_id)
    assert snapshot["status"] == "succeeded"

    request = runner.requests[-1]
    assert request.source_name == "my_script.py"
    assert "print('uploaded')" in request.code
    assert request.icon == ico
    assert [item.target_path for item in request.data_files] == ["config.json", "assets/logo.bin"]
    assert request.data_files[0].content == b'{"answer": 42}'
    assert request.options.exe_name == "my-app"
    assert request.options.onefile is False
    assert request.options.console is False
    assert request.options.uac_admin is True
    assert request.options.extra_packages == ["requests==2.32.3"]
    assert request.options.hidden_imports == ["pkg.sub"]
    assert request.options.collect_all == ["customtkinter"]
    assert request.options.version_info.file_version == "1.2.3"
    assert request.options.version_info.company == "Acme"


def test_data_path_mismatch_rejected(app_env):
    client, *_ = app_env
    files = [("data_files", ("config.json", b"{}", "application/json"))]
    data = {"code": "print(1)", "data_paths": json.dumps(["a.json", "b.json"])}
    response = client.post("/api/jobs", data=data, files=files)
    assert response.status_code == 400
    assert parse_error(response)["code"] == "INVALID_OPTIONS"


def test_unsafe_data_path_rejected(app_env):
    client, *_ = app_env
    files = [("data_files", ("config.json", b"{}", "application/json"))]
    data = {"code": "print(1)", "data_paths": json.dumps(["../evil.json"])}
    response = client.post("/api/jobs", data=data, files=files)
    assert response.status_code == 400
    assert parse_error(response)["code"] == "INVALID_OPTIONS"


def test_invalid_icon_rejected(app_env):
    client, *_ = app_env
    files = [
        ("source_file", ("main.py", b"print(1)", "text/x-python")),
        ("icon", ("app.ico", b"not-an-icon", "image/x-icon")),
    ]
    response = client.post("/api/jobs", files=files)
    assert response.status_code == 400
    assert parse_error(response)["code"] == "INVALID_ICON"


def test_source_with_bom_and_gbk_encoding(app_env):
    client, runner, *_ = app_env
    gbk_code = "# 中文注释\nprint('你好')\n".encode("gb18030")
    response = client.post(
        "/api/jobs",
        files={"source_file": ("gbk_demo.py", gbk_code, "text/x-python")},
    )
    assert response.status_code == 202, response.text
    wait_terminal(client, response.json()["job_id"])
    assert "你好" in runner.requests[-1].code

    bom_code = "\ufeffprint('bom')\n".encode("utf-8")
    response = client.post(
        "/api/jobs",
        files={"source_file": ("bom_demo.py", bom_code, "text/x-python")},
    )
    assert response.status_code == 202, response.text
    wait_terminal(client, response.json()["job_id"])
    assert runner.requests[-1].code == "print('bom')\n"


# ------------------------------------------------------------ queue / limits
def test_active_job_limit_and_download_not_ready(app_env):
    client, runner, settings, *_ = app_env
    runner.release.clear()
    runner.started.clear()

    first = submit_code(client, "print(1)\n", "one.py")
    assert first.status_code == 202
    first_id = first.json()["job_id"]
    assert runner.started.wait(timeout=3)

    early_download = client.get(f"/api/jobs/{first_id}/download")
    assert early_download.status_code == 409
    assert parse_error(early_download)["code"] == "JOB_NOT_READY"

    second = submit_code(client, "print(2)\n", "two.py")
    assert second.status_code == 202
    second_id = second.json()["job_id"]
    snapshot = client.get(f"/api/jobs/{second_id}").json()
    assert snapshot["status"] == "queued"
    assert snapshot["queue_position"] == 1

    # max_active_jobs_per_ip is 2 in this fixture, so a third active job is rejected.
    third = submit_code(client, "print(3)\n", "three.py")
    assert third.status_code == 429
    assert parse_error(third)["code"] == "TOO_MANY_ACTIVE_JOBS"

    runner.release.set()
    assert wait_terminal(client, first_id)["status"] == "succeeded"
    assert wait_terminal(client, second_id)["status"] == "succeeded"


def test_rate_limit(tmp_path: Path):
    settings = make_settings(tmp_path, rate_limit_jobs=2, max_active_jobs_per_ip=10)
    app = create_app(settings)
    runner = FakeRunner(settings)
    app.state.manager._runner = runner
    with TestClient(app) as client:
        for index in range(2):
            response = submit_code(client, f"print({index})\n")
            assert response.status_code == 202
            assert wait_terminal(client, response.json()["job_id"])["status"] == "succeeded"
        blocked = submit_code(client, "print(99)\n")
        assert blocked.status_code == 429
        error = parse_error(blocked)
        assert error["code"] == "RATE_LIMITED"
        assert "最多提交 2 个" in error["hint"]


def test_trust_proxy_uses_forwarded_client_ip(tmp_path: Path):
    settings = make_settings(tmp_path, rate_limit_jobs=1, max_active_jobs_per_ip=10, trust_proxy=True)
    app = create_app(settings)
    runner = FakeRunner(settings)
    app.state.manager._runner = runner
    payload = {"code": "print('proxy')\n", "filename": "proxy.py", "options": "{}"}
    with TestClient(app) as client:
        first = client.post("/api/jobs", data=payload, headers={"X-Forwarded-For": "203.0.113.7"})
        assert first.status_code == 202
        assert wait_terminal(client, first.json()["job_id"])["status"] == "succeeded"
        same_ip = client.post("/api/jobs", data=payload, headers={"X-Forwarded-For": "203.0.113.7, 10.0.0.1"})
        assert same_ip.status_code == 429
        other_ip = client.post("/api/jobs", data=payload, headers={"CF-Connecting-IP": "203.0.113.8"})
        assert other_ip.status_code == 202
        assert wait_terminal(client, other_ip.json()["job_id"])["status"] == "succeeded"


def test_delete_running_job_rejected(app_env):
    client, runner, *_ = app_env
    runner.release.clear()
    runner.started.clear()
    job_id = submit_code(client).json()["job_id"]
    assert runner.started.wait(timeout=3)
    response = client.delete(f"/api/jobs/{job_id}")
    assert response.status_code == 409
    assert parse_error(response)["code"] == "JOB_ACTIVE"
    runner.release.set()
    wait_terminal(client, job_id)


# --------------------------------------------------------------------- static
def test_static_frontend_is_served(tmp_path: Path):
    frontend = tmp_path / "frontend"
    (frontend / "assets").mkdir(parents=True)
    (frontend / "index.html").write_text("<html><body>Py2EXE Online</body></html>", encoding="utf-8")
    (frontend / "config.js").write_text("window.PY2EXE_CONFIG = { apiBase: '' };", encoding="utf-8")
    (frontend / "assets" / "app.css").write_text("body{}", encoding="utf-8")
    settings = make_settings(tmp_path, frontend_dir=frontend)
    app = create_app(settings)
    with TestClient(app) as client:
        root = client.get("/")
        assert root.status_code == 200
        assert "Py2EXE Online" in root.text
        config = client.get("/config.js")
        assert config.status_code == 200
        assert "PY2EXE_CONFIG" in config.text
        asset = client.get("/assets/app.css")
        assert asset.status_code == 200
