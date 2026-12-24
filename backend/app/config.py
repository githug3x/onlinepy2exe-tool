"""Application settings loaded from environment variables.

Every limit has a safe default so the service can be started with zero
configuration, while operators can tune it for their own build node.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent


def _load_dotenv() -> None:
    """Load backend/.env without requiring python-dotenv.

    Existing process environment variables always win, so values configured in
    a service manager or shell override the file.
    """
    path = BACKEND_DIR / ".env"
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return
    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or key in os.environ:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        os.environ[key] = value


_load_dotenv()


def _env_int(name: str, default: int, minimum: int = 0) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(value, minimum)


def _env_str(name: str, default: str) -> str:
    raw = os.getenv(name)
    return default if raw is None or raw.strip() == "" else raw.strip()


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    app_name: str = "Py2EXE Online"
    version: str = "1.0.0"

    # Input limits
    max_code_bytes: int = 256 * 1024
    max_data_files: int = 8
    max_data_file_bytes: int = 2 * 1024 * 1024
    max_data_total_bytes: int = 6 * 1024 * 1024
    max_icon_bytes: int = 512 * 1024
    max_artifact_bytes: int = 512 * 1024 * 1024
    max_request_bytes: int = 12 * 1024 * 1024
    max_dependencies: int = 20
    max_extra_packages: int = 10
    max_hidden_imports: int = 30
    max_collect_all: int = 15

    # Job lifecycle
    work_root: Path = field(default_factory=lambda: Path(os.getenv("WORK_ROOT", str(BACKEND_DIR / "work"))))
    job_ttl_seconds: int = 3600
    max_jobs: int = 100
    max_concurrent_builds: int = 1
    max_active_jobs_per_ip: int = 2
    rate_limit_jobs: int = 15
    rate_limit_window_seconds: int = 600

    # Build timeouts
    build_timeout_seconds: int = 420
    pip_timeout_seconds: int = 240
    artifact_ttl_seconds: int = 3600

    # Network / deployment
    allowed_origins: tuple[str, ...] = ("*",)
    trust_proxy: bool = False
    frontend_dir: Path = field(default_factory=lambda: PROJECT_DIR / "frontend")

    @classmethod
    def from_env(cls) -> "Settings":
        origins = tuple(
            origin.strip()
            for origin in os.getenv("ALLOWED_ORIGINS", "*").split(",")
            if origin.strip()
        ) or ("*",)
        frontend_raw = os.getenv("FRONTEND_DIR")
        return cls(
            max_code_bytes=_env_int("MAX_CODE_BYTES", 256 * 1024, 1024),
            max_data_files=_env_int("MAX_DATA_FILES", 8, 0),
            max_data_file_bytes=_env_int("MAX_DATA_FILE_BYTES", 2 * 1024 * 1024, 1024),
            max_data_total_bytes=_env_int("MAX_DATA_TOTAL_BYTES", 6 * 1024 * 1024, 1024),
            max_icon_bytes=_env_int("MAX_ICON_BYTES", 512 * 1024, 1024),
            max_artifact_bytes=_env_int("MAX_ARTIFACT_BYTES", 512 * 1024 * 1024, 1024 * 1024),
            max_request_bytes=_env_int("MAX_REQUEST_BYTES", 12 * 1024 * 1024, 64 * 1024),
            max_dependencies=_env_int("MAX_DEPENDENCIES", 20, 1),
            max_extra_packages=_env_int("MAX_EXTRA_PACKAGES", 10, 0),
            max_hidden_imports=_env_int("MAX_HIDDEN_IMPORTS", 30, 0),
            max_collect_all=_env_int("MAX_COLLECT_ALL", 15, 0),
            work_root=Path(_env_str("WORK_ROOT", str(BACKEND_DIR / "work"))),
            job_ttl_seconds=_env_int("JOB_TTL_SECONDS", 3600, 60),
            max_jobs=_env_int("MAX_JOBS", 100, 1),
            max_concurrent_builds=_env_int("MAX_CONCURRENT_BUILDS", 1, 1),
            max_active_jobs_per_ip=_env_int("MAX_ACTIVE_JOBS_PER_IP", 2, 1),
            rate_limit_jobs=_env_int("RATE_LIMIT_JOBS", 15, 1),
            rate_limit_window_seconds=_env_int("RATE_LIMIT_WINDOW_SECONDS", 600, 10),
            build_timeout_seconds=_env_int("BUILD_TIMEOUT_SECONDS", 420, 30),
            pip_timeout_seconds=_env_int("PIP_TIMEOUT_SECONDS", 240, 15),
            artifact_ttl_seconds=_env_int("ARTIFACT_TTL_SECONDS", 3600, 60),
            allowed_origins=origins,
            trust_proxy=_env_bool("TRUST_PROXY", False),
            frontend_dir=Path(frontend_raw) if frontend_raw else PROJECT_DIR / "frontend",
        )
