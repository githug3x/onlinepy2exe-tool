"""Publish a finished build artifact as a short-lived GitHub Release asset.

Runs only in the trusted publish job (after the untrusted build job has
finished) with a repository-scoped GITHUB_TOKEN.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

WORKER_URL = os.environ.get("WORKER_URL", "").rstrip("/")
CALLBACK_SECRET = os.environ.get("CALLBACK_SECRET", "")
JOB_ID = os.environ.get("JOB_ID", "")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
GITHUB_REPOSITORY = os.environ.get("RELEASE_REPO") or os.environ.get("GITHUB_REPOSITORY", "")
TARGET_REF = os.environ.get("TARGET_REF", "main")


def worker_post(path: str, payload: dict[str, Any]) -> None:
    if not WORKER_URL or not CALLBACK_SECRET:
        raise RuntimeError("WORKER_URL and CALLBACK_SECRET are required")
    request = urllib.request.Request(
        f"{WORKER_URL}{path}",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"X-Callback-Secret": CALLBACK_SECRET, "Content-Type": "application/json", "User-Agent": "onlinepy2exe-actions"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        response.read()


def github_request(method: str, url: str, payload: dict[str, Any] | None = None) -> Any:
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "onlinepy2exe-actions",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=60) as response:
        body = response.read()
        return json.loads(body.decode("utf-8")) if body else {}


def upload_asset(upload_url: str, filename: str, content: bytes) -> dict[str, Any]:
    url = f"{upload_url}?name={urllib.parse.quote(filename)}"
    request = urllib.request.Request(
        url,
        data=content,
        headers={
            "Authorization": f"Bearer {GITHUB_TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "onlinepy2exe-actions",
            "Content-Type": "application/octet-stream",
            "Content-Length": str(len(content)),
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.loads(response.read().decode("utf-8"))


def delete_release(tag: str) -> None:
    if not GITHUB_TOKEN or not GITHUB_REPOSITORY:
        return
    try:
        release = github_request("GET", f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases/tags/{urllib.parse.quote(tag)}")
        github_request("DELETE", f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases/{release['id']}")
        github_request("DELETE", f"https://api.github.com/repos/{GITHUB_REPOSITORY}/git/refs/tags/{urllib.parse.quote(tag)}")
    except Exception:  # noqa: BLE001
        pass


def fail(error: dict[str, Any]) -> None:
    try:
        worker_post(f"/internal/jobs/{JOB_ID}/update", {"status": "failed", "error": error})
    except Exception as exc:  # noqa: BLE001
        print(f"[publish] failed to report error: {exc}", file=sys.stderr)


def main() -> int:
    tag = f"py2exe-{JOB_ID}"
    release_created = False
    if not WORKER_URL or not CALLBACK_SECRET or not JOB_ID or not GITHUB_TOKEN or not GITHUB_REPOSITORY:
        print("WORKER_URL, CALLBACK_SECRET, JOB_ID, GITHUB_TOKEN and GITHUB_REPOSITORY are required", file=sys.stderr)
        return 2
    try:
        out_dir = Path.cwd() / "publish-output"
        metadata = json.loads((out_dir / "result.json").read_text(encoding="utf-8"))
        filename = str(metadata.get("filename") or "")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.(exe|zip)", filename):
            raise ValueError(f"unexpected artifact filename: {filename!r}")
        artifact_path = out_dir / filename
        if not artifact_path.is_file():
            raise FileNotFoundError(f"artifact not found: {filename}")
        content = artifact_path.read_bytes()
        if len(content) != int(metadata.get("size") or -1):
            raise ValueError("artifact size does not match build metadata")

        api_base = f"https://api.github.com/repos/{GITHUB_REPOSITORY}"
        try:
            release = github_request(
                "POST",
                f"{api_base}/releases",
                {
                    "tag_name": tag,
                    "target_commitish": TARGET_REF,
                    "name": f"Py2EXE build {JOB_ID[:8]}",
                    "body": "Temporary Py2EXE Online build artifact. It is deleted automatically after expiry.",
                    "draft": False,
                    "prerelease": True,
                },
            )
            release_created = True
        except urllib.error.HTTPError as exc:
            if exc.code != 422:
                raise
            release = github_request("GET", f"{api_base}/releases/tags/{tag}")
            release_created = True

        upload_asset(str(release["upload_url"]).split("{", 1)[0], filename, content)

        result = {
            "filename": filename,
            "size": int(metadata["size"]),
            "sha256": str(metadata["sha256"]),
            "artifact_type": str(metadata.get("artifact_type") or ("zip" if filename.endswith(".zip") else "exe")),
            "platform": str(metadata.get("platform") or "windows"),
            "exe_name": str(metadata.get("exe_name") or Path(filename).stem),
            "onefile": bool(metadata.get("onefile", True)),
            "source_name": str(metadata.get("source_name") or "main.py"),
            "dependencies": metadata.get("dependencies") or [],
            "warnings": metadata.get("warnings") or [],
            "notes": metadata.get("notes") or [],
            "build_seconds": float(metadata.get("build_seconds") or 0),
        }
        worker_post(f"/internal/jobs/{JOB_ID}/complete", {"result": result, "release_tag": tag})
        print(f"[publish] released {filename} as {tag}")
        return 0
    except Exception as exc:  # noqa: BLE001
        if release_created:
            delete_release(tag)
        detail = f"{type(exc).__name__}: {exc}"[:1200]
        fail(
            {
                "code": "BUILD_FAILED",
                "message": "生成文件发布失败",
                "hint": "请稍后重试；若问题持续出现，请检查 GitHub Releases 权限与仓库设置。",
                "detail": detail,
            }
        )
        print(f"[publish] error: {detail}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
