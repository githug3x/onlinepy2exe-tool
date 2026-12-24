"""End-to-end tests that run the real PyInstaller pipeline.

Run with:  python -m pytest -m integration
These tests build real executables and execute them, so they are slower.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.builder import IS_WINDOWS
from app.config import Settings
from app.main import create_app
from test_security import make_ico

pytestmark = pytest.mark.integration


def _client(tmp_path: Path):
    settings = Settings(
        work_root=tmp_path / "work",
        frontend_dir=tmp_path / "frontend",
        build_timeout_seconds=300,
        pip_timeout_seconds=180,
        job_ttl_seconds=3600,
    )
    app = create_app(settings)
    return app, TestClient(app)


def _read_events(client: TestClient, job_id: str) -> list[dict]:
    events: list[dict] = []
    with client.stream("GET", f"/api/jobs/{job_id}/events") as response:
        assert response.status_code == 200
        for line in response.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


def test_real_onefile_build_with_auto_dependency(tmp_path: Path):
    code = (
        "import json, os, sys\n"
        "import six\n"
        "\n"
        "def resource_path(rel):\n"
        "    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))\n"
        "    return os.path.join(base, rel)\n"
        "\n"
        "with open(resource_path('config.json'), encoding='utf-8') as fh:\n"
        "    cfg = json.load(fh)\n"
        "arg = sys.argv[1] if len(sys.argv) > 1 else 'none'\n"
        "print('RESULT', six.__version__, cfg['answer'], arg)\n"
    )
    options = {
        "exe_name": "hello-six",
        "console": True,
        "onefile": True,
        "clean": True,
        "version_info": {
            "file_version": "1.2.3.0",
            "product_version": "1.2.3",
            "company": "Py2EXE Test",
            "product_name": "Hello Six",
            "file_description": "Integration test executable",
        },
    }
    files = [
        ("source_file", ("hello_six.py", code.encode("utf-8"), "text/x-python")),
        ("icon", ("app.ico", make_ico(), "image/x-icon")),
        ("data_files", ("config.json", b'{"answer": 42}', "application/json")),
    ]
    data = {"options": json.dumps(options), "data_paths": json.dumps(["config.json"])}

    app, client = _client(tmp_path)
    with client:
        submit = client.post("/api/jobs", data=data, files=files)
        assert submit.status_code == 202, submit.text
        job_id = submit.json()["job_id"]
        events = _read_events(client, job_id)
        done = events[-1]
        assert done["type"] == "done", events[-3:]
        assert done["status"] == "succeeded", done
        result = done["result"]

        stages = [event["stage"] for event in events if event["type"] == "progress"]
        assert "validate" in stages and "analyze" in stages
        assert "install" in stages and "build" in stages and "collect" in stages

        six_dep = next(dep for dep in result["dependencies"] if dep["package"] == "six")
        assert six_dep["action"] == "install"  # six is not installed in the venv

        expected_name = "hello-six.exe" if IS_WINDOWS else "hello-six"
        assert result["filename"] == expected_name
        assert result["size"] > 100_000
        assert result["artifact_type"] == ("exe" if IS_WINDOWS else "binary")

        download = client.get(f"/api/jobs/{job_id}/download")
        assert download.status_code == 200
        content = download.content
        assert len(content) == result["size"]
        assert hashlib.sha256(content).hexdigest() == result["sha256"]
        if IS_WINDOWS:
            assert content[:2] == b"MZ"
            assert "Hello Six".encode("utf-16le") in content

        # Execute the generated binary and verify bundled dependency + data file.
        artifact = Path(app.state.manager._jobs[job_id].artifact_path)
        proc = subprocess.run(
            [str(artifact), "ARG"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
        )
        assert proc.returncode == 0, proc.stderr
        assert "RESULT" in proc.stdout
        assert "42" in proc.stdout
        assert "ARG" in proc.stdout


def test_real_onedir_build_is_zipped_and_runnable(tmp_path: Path):
    code = "print('onedir-ok')\n"
    options = {"exe_name": "dir-demo", "console": True, "onefile": False, "clean": True}
    app, client = _client(tmp_path)
    with client:
        submit = client.post(
            "/api/jobs",
            data={"code": code, "filename": "dir_demo.py", "options": json.dumps(options)},
        )
        assert submit.status_code == 202, submit.text
        job_id = submit.json()["job_id"]
        events = _read_events(client, job_id)
        done = events[-1]
        assert done["status"] == "succeeded", done
        result = done["result"]
        assert result["artifact_type"] == "zip"
        assert result["filename"].endswith(".zip")

        download = client.get(f"/api/jobs/{job_id}/download")
        assert download.status_code == 200
        archive_bytes = download.content
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
            names = archive.namelist()
            exe_rel = "dir-demo/dir-demo.exe" if IS_WINDOWS else "dir-demo/dir-demo"
            assert exe_rel in names
            extract_dir = Path(tempfile.mkdtemp(prefix="py2exe-onedir-"))
            try:
                archive.extractall(extract_dir)
                exe_path = extract_dir / exe_rel
                proc = subprocess.run(
                    [str(exe_path)],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=90,
                )
                assert proc.returncode == 0, proc.stderr
                assert "onedir-ok" in proc.stdout
            finally:
                shutil.rmtree(extract_dir, ignore_errors=True)
