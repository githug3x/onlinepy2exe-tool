"""FastAPI application: conversion API, SSE progress stream and static frontend."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import logging
import platform
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, Header, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from . import __version__
from .analyzer import LIBRARIES, validate_code
from .builder import BuildPipeline, platform_name
from .config import Settings
from .errors import AppError
from .jobs import JobManager
from .models import BuildOptions, BuildRequest, DataFile
from .security import (
    parse_version_number,
    sanitize_data_path,
    sanitize_exe_name,
    sanitize_source_filename,
    validate_icon_bytes,
    validate_module_name,
    validate_package_spec,
)

logger = logging.getLogger("py2exe")

PLATFORM_LABELS = {"windows": "Windows", "linux": "Linux", "macos": "macOS", "unknown": "Unknown"}


def _package_version(dist_name: str) -> str | None:
    try:
        return importlib.metadata.version(dist_name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _client_ip(request: Request, settings: Settings) -> str:
    if settings.trust_proxy:
        cf_ip = request.headers.get("cf-connecting-ip", "").strip()
        if cf_ip:
            return cf_ip
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded.strip():
            return forwarded.split(",")[0].strip() or "unknown"
    return request.client.host if request.client else "unknown"


def _decode_source(raw: bytes) -> str:
    if b"\x00" in raw:
        raise AppError(
            "INVALID_INPUT",
            "文件内容不是文本格式的 Python 源码",
            hint="请确认上传的是 .py 文件，而不是二进制文件或压缩包。",
        )
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise AppError(
        "INVALID_INPUT",
        "无法识别源代码文件的文本编码",
        hint="请将文件另存为 UTF-8 编码后重新上传。",
    )


def _options_validation_error(exc: ValidationError) -> AppError:
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = ".".join(str(part) for part in first.get("loc", ()))
    error_type = first.get("type", "")
    raw_message = first.get("msg", "参数无效")
    if error_type == "extra_forbidden":
        message = f"不支持的构建选项：{loc}"
        hint = "请刷新页面以使用最新的选项表单，或移除多余的字段。"
    elif error_type in {"greater_than_equal", "less_than_equal"}:
        message = f"构建选项 {loc} 超出允许范围"
        hint = "请检查优化级别（0-2）等数值选项。"
    else:
        message = f"构建选项无效{f'（{loc}）' if loc else ''}：{raw_message}"
        hint = "请检查选项类型与取值后重试。"
    return AppError("INVALID_OPTIONS", message, hint=hint, detail=str(exc)[:1500], status_code=422)


def _library_catalogue() -> list[dict[str, Any]]:
    seen: set[str] = set()
    items: list[dict[str, Any]] = []
    for spec in LIBRARIES:
        key = spec.package.lower()
        if key in seen:
            continue
        seen.add(key)
        items.append(
            {
                "module": spec.module,
                "package": spec.package,
                "imports": list(spec.imports),
                "auto_collect": spec.collect_all,
                "heavy": spec.heavy,
                "note": spec.note,
            }
        )
    return items


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    pipeline = BuildPipeline(settings)
    manager = JobManager(settings, pipeline.run)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        manager.start()
        try:
            yield
        finally:
            manager.shutdown()

    app = FastAPI(
        title=f"{settings.app_name} API",
        version=settings.version,
        description=(
            "Upload Python source code and receive a downloadable executable built with PyInstaller. "
            "Progress is streamed as Server-Sent Events."
        ),
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.manager = manager

    # ------------------------------------------------------------- middleware
    @app.middleware("http")
    async def limit_request_size(request: Request, call_next):
        if request.method == "POST" and request.url.path.rstrip("/") == "/api/jobs":
            content_length = request.headers.get("content-length")
            if content_length:
                try:
                    too_large = int(content_length) > settings.max_request_bytes
                except ValueError:
                    too_large = False
                if too_large:
                    error = AppError(
                        "PAYLOAD_TOO_LARGE",
                        "请求体过大",
                        hint=(
                            f"单次提交的代码、图标与附加数据总大小不能超过 "
                            f"{settings.max_request_bytes // 1024 // 1024} MB。"
                        ),
                        status_code=413,
                    )
                    return JSONResponse(status_code=413, content={"error": error.to_dict()})
        return await call_next(request)

    origins = list(settings.allowed_origins)
    allow_all = "*" in origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if allow_all else origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )

    # ------------------------------------------------------- exception handlers
    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"error": exc.to_dict()})

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        loc = ".".join(str(part) for part in first.get("loc", ()) if part not in ("body", "query", "path"))
        msg = first.get("msg", "请求参数无效")
        error = AppError(
            "INVALID_INPUT",
            f"请求参数无效{f'（{loc}）' if loc else ''}：{msg}",
            hint="请检查提交的表单字段与文件格式。",
            status_code=422,
        )
        return JSONResponse(status_code=422, content={"error": error.to_dict()})

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error while serving %s %s", request.method, request.url.path)
        error = AppError(
            "INTERNAL_ERROR",
            "服务器内部错误",
            hint="请稍后重试；若问题持续出现，请查看服务端日志。",
            status_code=500,
        )
        return JSONResponse(status_code=500, content={"error": error.to_dict()})

    # ------------------------------------------------------------------ routes
    @app.get("/api/health", tags=["system"])
    async def health() -> dict[str, Any]:
        pyinstaller_version = _package_version("pyinstaller")
        key = platform_name()
        return {
            "status": "ok",
            "service": settings.app_name,
            "version": settings.version,
            "platform": key,
            "platform_label": PLATFORM_LABELS.get(key, key),
            "python_version": platform.python_version(),
            "pyinstaller_version": pyinstaller_version,
            "pyinstaller_ready": importlib.util.find_spec("PyInstaller") is not None,
            "limits": {
                "max_code_bytes": settings.max_code_bytes,
                "max_data_files": settings.max_data_files,
                "max_data_file_bytes": settings.max_data_file_bytes,
                "max_data_total_bytes": settings.max_data_total_bytes,
                "max_icon_bytes": settings.max_icon_bytes,
                "max_artifact_bytes": settings.max_artifact_bytes,
                "max_dependencies": settings.max_dependencies,
                "max_extra_packages": settings.max_extra_packages,
                "max_hidden_imports": settings.max_hidden_imports,
                "max_collect_all": settings.max_collect_all,
                "job_ttl_seconds": settings.job_ttl_seconds,
                "max_active_jobs_per_ip": settings.max_active_jobs_per_ip,
                "max_concurrent_builds": settings.max_concurrent_builds,
                "build_timeout_seconds": settings.build_timeout_seconds,
                "rate_limit_jobs": settings.rate_limit_jobs,
            },
            "stats": manager.stats(),
            "time": time.time(),
        }

    @app.get("/api/libraries", tags=["system"])
    async def libraries() -> dict[str, Any]:
        return {"libraries": _library_catalogue()}

    @app.post("/api/jobs", status_code=202, tags=["jobs"])
    async def create_job(
        request: Request,
        code: str | None = Form(default=None),
        filename: str | None = Form(default=None),
        options: str | None = Form(default=None),
        data_paths: str | None = Form(default=None),
        source_file: UploadFile | None = File(default=None),
        icon: UploadFile | None = File(default=None),
        data_files: list[UploadFile] | None = File(default=None),
    ) -> JSONResponse:
        # 1. Source code: uploaded file wins over pasted text.
        if source_file is not None and source_file.filename:
            source_name = sanitize_source_filename(source_file.filename)
            raw = await source_file.read(settings.max_code_bytes + 1)
            if len(raw) > settings.max_code_bytes:
                raise AppError(
                    "CODE_TOO_LARGE",
                    f"源代码文件超过大小上限（{settings.max_code_bytes // 1024} KB）",
                    hint="请精简代码或将项目拆分为多个脚本后分次转换。",
                    status_code=413,
                )
            code_text = _decode_source(raw)
        else:
            if code is None or not code.strip():
                raise AppError(
                    "INVALID_INPUT",
                    "请提供 Python 代码",
                    hint="在编辑器中粘贴代码，或上传 .py / .pyw 文件。",
                )
            source_name = sanitize_source_filename(filename) if filename else "main.py"
            code_text = code

        if len(code_text.encode("utf-8")) > settings.max_code_bytes:
            raise AppError(
                "CODE_TOO_LARGE",
                f"代码大小超过上限（{settings.max_code_bytes // 1024} KB）",
                hint="请精简代码或拆分项目后分次转换。",
                status_code=413,
            )

        # 2. Options.
        raw_options: Any = {}
        if options:
            try:
                raw_options = json.loads(options)
            except json.JSONDecodeError as exc:
                raise AppError(
                    "INVALID_OPTIONS",
                    "构建选项不是有效的 JSON",
                    hint="请刷新页面后重新填写构建选项。",
                    detail=str(exc),
                ) from exc
        if not isinstance(raw_options, dict):
            raise AppError("INVALID_OPTIONS", "构建选项必须是一个 JSON 对象")
        try:
            build_options = BuildOptions.model_validate(raw_options)
        except ValidationError as exc:
            raise _options_validation_error(exc) from exc

        if len(build_options.hidden_imports) > settings.max_hidden_imports:
            raise AppError("INVALID_OPTIONS", f"隐藏导入最多 {settings.max_hidden_imports} 项")
        if len(build_options.collect_all) > settings.max_collect_all:
            raise AppError("INVALID_OPTIONS", f"强制收集模块最多 {settings.max_collect_all} 项")
        if len(build_options.extra_packages) > settings.max_extra_packages:
            raise AppError("INVALID_OPTIONS", f"额外依赖最多 {settings.max_extra_packages} 项")

        fallback_name = Path(source_name).stem or "app"
        build_options = build_options.model_copy(
            update={"exe_name": sanitize_exe_name(build_options.exe_name, fallback=fallback_name)}
        )
        # Validate list entries synchronously so mistakes are reported immediately.
        build_options.hidden_imports = [
            validate_module_name(item, field_label="隐藏导入模块名") for item in build_options.hidden_imports
        ]
        build_options.collect_all = [
            validate_module_name(item, field_label="强制收集模块名") for item in build_options.collect_all
        ]
        build_options.extra_packages = [validate_package_spec(item) for item in build_options.extra_packages]
        parse_version_number(build_options.version_info.file_version, field_label="文件版本号")
        parse_version_number(
            build_options.version_info.product_version or build_options.version_info.file_version,
            field_label="产品版本号",
        )

        # 3. Icon.
        icon_bytes: bytes | None = None
        icon_name = ""
        if icon is not None and icon.filename:
            icon_bytes = await icon.read(settings.max_icon_bytes + 1)
            if len(icon_bytes) > settings.max_icon_bytes:
                raise AppError(
                    "ICON_TOO_LARGE",
                    f"图标文件超过大小上限（{settings.max_icon_bytes // 1024} KB）",
                    hint="请压缩图标文件后重试。",
                    status_code=413,
                )
            validate_icon_bytes(icon_bytes, icon.filename, settings.max_icon_bytes)
            icon_name = icon.filename

        # 4. Extra data files.
        uploads = [item for item in (data_files or []) if item is not None and item.filename]
        if len(uploads) > settings.max_data_files:
            raise AppError(
                "INVALID_OPTIONS",
                f"附加数据文件最多 {settings.max_data_files} 个",
                hint="请减少附加文件数量后重试。",
            )
        target_paths: list[str] = []
        if data_paths:
            try:
                parsed_paths = json.loads(data_paths)
            except json.JSONDecodeError as exc:
                raise AppError("INVALID_OPTIONS", "附加数据路径参数格式无效") from exc
            if not isinstance(parsed_paths, list) or not all(isinstance(p, str) for p in parsed_paths):
                raise AppError("INVALID_OPTIONS", "附加数据路径参数必须是字符串数组")
            target_paths = parsed_paths
        if target_paths and len(target_paths) != len(uploads):
            raise AppError("INVALID_OPTIONS", "附加数据文件与目标路径数量不一致")

        data_items: list[DataFile] = []
        total_data = 0
        seen_targets: set[str] = set()
        for index, upload in enumerate(uploads):
            raw_name = (upload.filename or f"file-{index + 1}").replace("\\", "/").split("/")[-1]
            target = sanitize_data_path(target_paths[index] if index < len(target_paths) else raw_name)
            if target in seen_targets:
                raise AppError("INVALID_OPTIONS", f"附加数据目标路径重复：{target}")
            seen_targets.add(target)
            remaining = settings.max_data_total_bytes - total_data
            read_limit = min(settings.max_data_file_bytes, remaining)
            content = await upload.read(read_limit + 1)
            if len(content) > settings.max_data_file_bytes:
                raise AppError(
                    "DATA_FILE_TOO_LARGE",
                    f"附加数据文件 {raw_name} 超过单文件上限（{settings.max_data_file_bytes // 1024} KB）",
                    hint="请压缩或拆分数据文件后重试。",
                    status_code=413,
                )
            total_data += len(content)
            if total_data > settings.max_data_total_bytes:
                raise AppError(
                    "DATA_FILE_TOO_LARGE",
                    f"附加数据文件总大小超过上限（{settings.max_data_total_bytes // 1024 // 1024} MB）",
                    hint="请减少附加数据文件后重试。",
                    status_code=413,
                )
            data_items.append(DataFile(filename=raw_name, target_path=target, content=content))

        # 5. Fast syntax validation before the job is queued.
        normalized_code, _tree = validate_code(code_text, source_name, max_bytes=settings.max_code_bytes)

        build_request = BuildRequest(
            code=normalized_code,
            source_name=source_name,
            options=build_options,
            icon=icon_bytes,
            icon_name=icon_name,
            data_files=data_items,
            client_ip=_client_ip(request, settings),
        )
        job = manager.submit(build_request)
        return JSONResponse(
            status_code=202,
            content={
                "job_id": job.id,
                "status": job.status,
                "stream_url": f"/api/jobs/{job.id}/events",
                "status_url": f"/api/jobs/{job.id}",
            },
        )

    @app.get("/api/jobs/{job_id}", tags=["jobs"])
    async def get_job(job_id: str) -> dict[str, Any]:
        return manager.snapshot(job_id)

    @app.get("/api/jobs/{job_id}/events", tags=["jobs"])
    async def job_events(
        job_id: str,
        after: int = Query(default=0, ge=0),
        last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    ) -> StreamingResponse:
        manager.require_job(job_id)
        cursor = after
        if last_event_id is not None:
            try:
                cursor = max(0, int(last_event_id.strip()))
            except ValueError:
                cursor = after
        return StreamingResponse(
            manager.stream(job_id, cursor),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get("/api/jobs/{job_id}/download", tags=["jobs"])
    async def download_job(job_id: str) -> FileResponse:
        path, filename, _size = manager.get_download(job_id)
        return FileResponse(
            path,
            filename=filename,
            media_type="application/octet-stream",
            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
        )

    @app.delete("/api/jobs/{job_id}", status_code=204, tags=["jobs"])
    async def delete_job(job_id: str) -> Response:
        manager.delete_job(job_id)
        return Response(status_code=204)

    # --------------------------------------------------------- static frontend
    frontend_dir = settings.frontend_dir
    assets_dir = frontend_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/config.js", include_in_schema=False)
    async def frontend_config() -> FileResponse:
        path = frontend_dir / "config.js"
        if not path.is_file():
            raise AppError("NOT_FOUND", "配置文件不存在", status_code=404)
        return FileResponse(path, media_type="application/javascript", headers={"Cache-Control": "no-cache"})

    @app.get("/", include_in_schema=False)
    async def index() -> Response:
        path = frontend_dir / "index.html"
        if path.is_file():
            return FileResponse(path, media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-cache"})
        return JSONResponse(
            {
                "service": settings.app_name,
                "version": settings.version,
                "health": "/api/health",
                "docs": "/docs",
            }
        )

    return app


app = create_app()
