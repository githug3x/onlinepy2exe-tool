"""PyInstaller build pipeline.

The pipeline runs one conversion job in an isolated job directory:

    validate -> analyse imports -> install missing deps -> PyInstaller -> artifact

All subprocesses are invoked with argument lists (never a shell), run with a
timeout, and their combined output is streamed back to the job as log events.
"""

from __future__ import annotations

import hashlib
import importlib.util
import os
import platform as platform_module
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import zipfile
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .analyzer import Dependency, _module_available, analyze_tree, validate_code
from .config import Settings
from .errors import AppError
from .models import BuildRequest, BuildOptions
from .security import (
    clean_short_text,
    normalize_dist_name,
    package_name_from_spec,
    parse_version_number,
    sanitize_data_path,
    sanitize_exe_name,
    sanitize_source_filename,
    validate_icon_bytes,
    validate_module_name,
    validate_package_spec,
)

IS_WINDOWS = os.name == "nt"


def platform_name() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    if sys.platform.startswith("linux"):
        return "linux"
    return "unknown"


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


@dataclass
class BuildResult:
    artifact_path: Path
    filename: str
    size: int
    sha256: str
    artifact_type: str
    platform: str
    exe_name: str
    onefile: bool
    source_name: str
    dependencies: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    build_seconds: float = 0.0

    def to_public_dict(self, job_id: str, expires_at: float) -> dict[str, Any]:
        return {
            "filename": self.filename,
            "size": self.size,
            "sha256": self.sha256,
            "artifact_type": self.artifact_type,
            "platform": self.platform,
            "exe_name": self.exe_name,
            "onefile": self.onefile,
            "source_name": self.source_name,
            "dependencies": self.dependencies,
            "warnings": self.warnings,
            "notes": self.notes,
            "build_seconds": self.build_seconds,
            "expires_at": expires_at,
            "download_url": f"/api/jobs/{job_id}/download",
        }


@dataclass
class _RunResult:
    returncode: int
    timed_out: bool
    tail: list[str]


class BuildPipeline:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    # ------------------------------------------------------------------ public
    def run(self, request: BuildRequest, handle: Any) -> BuildResult:
        started = time.monotonic()
        job_id = handle.job_id
        job_dir = self.settings.work_root / job_id
        dirs = {
            "src": job_dir / "src",
            "deps": job_dir / "deps",
            "dist": job_dir / "dist",
            "build": job_dir / "build",
            "spec": job_dir / "spec",
            "assets": job_dir / "assets",
        }

        try:
            if importlib.util.find_spec("PyInstaller") is None:
                raise AppError(
                    "PYINSTALLER_UNAVAILABLE",
                    "构建节点尚未安装 PyInstaller",
                    hint="请在构建节点执行 pip install -r backend/requirements.txt 后重试。",
                    status_code=503,
                )

            handle.progress("validate", 4, "正在校验代码语法与构建参数…")
            source_name = sanitize_source_filename(request.source_name or "main.py")
            code, tree = validate_code(request.code, source_name, max_bytes=self.settings.max_code_bytes)
            options = self._normalize_options(request.options, source_name)

            handle.progress("analyze", 10, "正在分析 import 依赖…")
            analysis = analyze_tree(tree, source_name)
            warnings = list(analysis.warnings)
            notes = list(analysis.notes)
            if platform_name() != "windows":
                warnings.append(
                    "当前构建节点运行在 "
                    f"{platform_module.system()}，PyInstaller 只能生成当前系统的可执行文件，而不是 Windows .exe。"
                )

            # Build the dependency plan and pip install list.
            install_map: dict[str, str] = {}
            dep_plan: list[dict[str, Any]] = []
            for dep in analysis.dependencies:
                if len(dep_plan) >= self.settings.max_dependencies:
                    warnings.append(
                        f"检测到的第三方依赖超过 {self.settings.max_dependencies} 个，其余依赖未自动处理。"
                    )
                    break
                available = any(_module_available(module) for module in dep.modules)
                if available:
                    action = "installed"
                elif options.auto_install:
                    action = "install"
                    install_map.setdefault(normalize_dist_name(dep.package), dep.package)
                else:
                    action = "missing"
                    warnings.append(
                        f"缺少依赖 {dep.package}，且已关闭自动安装；如代码必须使用该库，构建可能失败。"
                    )
                dep_plan.append(
                    {
                        "module": dep.modules[0] if dep.modules else dep.package,
                        "package": dep.package,
                        "action": action,
                        "heavy": dep.heavy,
                        "collect_all": dep.collect_all,
                    }
                )

            for raw_spec in options.extra_packages:
                spec = validate_package_spec(raw_spec)
                install_map[normalize_dist_name(package_name_from_spec(spec))] = spec

            # Collect-all: user list + libraries known to need their data files.
            collect_all = [validate_module_name(m, field_label="collect-all 模块名") for m in options.collect_all]
            for dep in analysis.dependencies:
                if dep.collect_all and dep.modules:
                    if dep.package in install_map.values() or any(
                        _module_available(module) for module in dep.modules
                    ):
                        collect_all.append(dep.modules[0])
            collect_all = _dedupe(collect_all)[: self.settings.max_collect_all]
            hidden_imports = _dedupe(
                [validate_module_name(m, field_label="隐藏导入模块名") for m in options.hidden_imports]
            )

            if analysis.dependencies:
                names = "、".join(dep.package for dep in analysis.dependencies)
                handle.progress("analyze", 16, f"检测到 {len(analysis.dependencies)} 个第三方依赖：{names}")
            else:
                handle.progress("analyze", 16, "未检测到需要额外安装的第三方依赖")
            for warning in warnings:
                handle.log(f"[warn] {warning}")

            # Prepare isolated directories.
            if job_dir.exists():
                shutil.rmtree(job_dir, ignore_errors=True)
            for path in dirs.values():
                path.mkdir(parents=True, exist_ok=True)
            entry = dirs["src"] / "main.py"
            entry.write_text(code, encoding="utf-8", newline="\n")

            icon_path: Path | None = None
            if request.icon is not None:
                validate_icon_bytes(request.icon, request.icon_name or "icon.ico", self.settings.max_icon_bytes)
                icon_path = dirs["assets"] / "icon.ico"
                icon_path.write_bytes(request.icon)

            add_data = self._prepare_data_files(request, dirs["assets"], warnings)

            # Install missing / explicitly requested packages into a job-local dir.
            install_list = list(install_map.values())
            if install_list:
                handle.progress("install", 22, f"正在安装依赖：{', '.join(install_list)}")
                pip_cmd = [
                    sys.executable, "-m", "pip", "install",
                    "--disable-pip-version-check", "--no-input",
                    "--no-warn-script-location", "--target", str(dirs["deps"]),
                    *install_list,
                ]
                env = self._subprocess_env(dirs["deps"], include_deps=False)
                result = self._run_streaming(
                    pip_cmd, cwd=job_dir, env=env,
                    timeout=self.settings.pip_timeout_seconds,
                    handle=handle, prefix="pip",
                )
                if result.timed_out:
                    raise AppError(
                        "BUILD_TIMEOUT",
                        f"依赖安装超时（超过 {self.settings.pip_timeout_seconds} 秒）",
                        hint="请减少依赖数量或稍后重试；大型库（如 torch、tensorflow）建议改用文件夹模式并在更强配置的构建节点上打包。",
                        detail="\n".join(result.tail[-25:]),
                        status_code=504,
                    )
                if result.returncode != 0:
                    raise self._pip_error(result.tail, install_list)
                handle.progress("install", 48, "依赖安装完成")
            else:
                handle.progress("install", 48, "无需安装额外依赖，跳过 pip 安装")

            has_deps = any(dirs["deps"].iterdir())

            # Run PyInstaller.
            handle.progress("build", 55, "正在调用 PyInstaller 分析模块并打包…")
            cmd = self._pyinstaller_command(
                dirs=dirs, entry=entry, options=options, exe_name=options.exe_name,
                has_deps=has_deps, hidden_imports=hidden_imports,
                collect_all=collect_all, add_data=add_data, icon_path=icon_path,
            )
            build_env = self._subprocess_env(dirs["deps"], include_deps=has_deps)
            progress_state = {"value": 55}

            def on_build_line(line: str) -> None:
                current = progress_state["value"]
                new_value = current
                message = ""
                if "Building PYZ" in line:
                    new_value, message = max(current, 68), "正在构建 PYZ 字节码归档…"
                elif "Building PKG" in line:
                    new_value, message = max(current, 76), "正在组装单文件可执行程序…"
                elif "Building EXE" in line:
                    new_value, message = max(current, 78), "正在生成可执行文件…"
                elif "Building COLLECT" in line:
                    new_value, message = max(current, 82), "正在收集运行时文件…"
                elif line.startswith("INFO:"):
                    new_value = min(90, current + 1)
                if new_value != current and new_value <= 90:
                    progress_state["value"] = new_value
                    handle.progress(
                        "build", new_value,
                        message or f"PyInstaller 正在打包…（{new_value}%）",
                    )

            result = self._run_streaming(
                cmd, cwd=job_dir, env=build_env,
                timeout=self.settings.build_timeout_seconds,
                handle=handle, prefix="pyinstaller", on_line=on_build_line,
            )
            if result.timed_out:
                raise AppError(
                    "BUILD_TIMEOUT",
                    f"打包超时（超过 {self.settings.build_timeout_seconds} 秒）",
                    hint="依赖体积过大或构建节点繁忙；请减少依赖、改用文件夹模式，或稍后重试。",
                    detail="\n".join(result.tail[-25:]),
                    status_code=504,
                )
            if result.returncode != 0:
                raise self._pyinstaller_error(result.tail, options)

            handle.progress("collect", 94, "PyInstaller 构建完成，正在整理产物…")
            artifact_path, download_name, artifact_type = self._collect_artifact(
                dirs["dist"], job_dir, options
            )
            size = artifact_path.stat().st_size
            if size > self.settings.max_artifact_bytes:
                raise AppError(
                    "ARTIFACT_TOO_LARGE",
                    f"生成的程序过大（{size / 1024 / 1024:.1f} MB），超过上限 {self.settings.max_artifact_bytes // 1024 // 1024} MB",
                    hint="请减少依赖（尤其是 torch、tensorflow 等大型库），或改用文件夹模式后重试。",
                    status_code=413,
                )
            digest = self._sha256(artifact_path)
            elapsed = round(time.monotonic() - started, 2)

            # Remove intermediates; keep only the downloadable artifact.
            for key in ("src", "deps", "build", "spec", "assets"):
                shutil.rmtree(dirs[key], ignore_errors=True)
            shutil.rmtree(dirs["dist"], ignore_errors=True)

            build_result = BuildResult(
                artifact_path=artifact_path,
                filename=download_name,
                size=size,
                sha256=digest,
                artifact_type=artifact_type,
                platform=platform_name(),
                exe_name=options.exe_name,
                onefile=options.onefile,
                source_name=source_name,
                dependencies=dep_plan,
                warnings=_dedupe(warnings),
                notes=_dedupe(notes),
                build_seconds=elapsed,
            )
            handle.progress("done", 100, "转换完成，正在准备下载链接…")
            return build_result
        except BaseException:
            shutil.rmtree(job_dir, ignore_errors=True)
            raise

    # ------------------------------------------------------------- validation
    def _normalize_options(self, options: BuildOptions, source_name: str) -> BuildOptions:
        fallback = source_name.rsplit(".", 1)[0] or "app"
        exe_name = sanitize_exe_name(options.exe_name, fallback=fallback)
        vi = options.version_info
        file_version = (vi.file_version or "1.0.0.0").strip()
        product_version = (vi.product_version or file_version).strip()
        parse_version_number(file_version, field_label="文件版本号")
        parse_version_number(product_version, field_label="产品版本号")
        normalized_vi = vi.model_copy(
            update={
                "file_version": file_version,
                "product_version": product_version,
                "company": clean_short_text(vi.company, max_length=80),
                "product_name": clean_short_text(vi.product_name, max_length=80),
                "file_description": clean_short_text(vi.file_description, max_length=160),
                "copyright": clean_short_text(vi.copyright, max_length=160),
            }
        )
        return options.model_copy(update={"exe_name": exe_name, "version_info": normalized_vi})

    def _prepare_data_files(self, request: BuildRequest, assets_dir: Path, warnings: list[str]) -> list[tuple[Path, str]]:
        if len(request.data_files) > self.settings.max_data_files:
            raise AppError(
                "INVALID_OPTIONS",
                f"附加数据文件最多 {self.settings.max_data_files} 个",
                hint="请减少附加文件数量后重试。",
            )
        add_data: list[tuple[Path, str]] = []
        seen_targets: set[str] = set()
        total = 0
        data_root = assets_dir / "data"
        for item in request.data_files:
            target = sanitize_data_path(item.target_path)
            if target in seen_targets:
                raise AppError("INVALID_OPTIONS", f"附加数据目标路径重复：{target}")
            seen_targets.add(target)
            if len(item.content) > self.settings.max_data_file_bytes:
                raise AppError(
                    "DATA_FILE_TOO_LARGE",
                    f"附加数据文件 {item.filename} 超过单文件上限 {self.settings.max_data_file_bytes // 1024} KB",
                    status_code=413,
                )
            total += len(item.content)
            if total > self.settings.max_data_total_bytes:
                raise AppError(
                    "DATA_FILE_TOO_LARGE",
                    f"附加数据文件总大小超过上限 {self.settings.max_data_total_bytes // 1024 // 1024} MB",
                    status_code=413,
                )
            destination = data_root / Path(*target.split("/"))
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(item.content)
            dest_dir = target.rsplit("/", 1)[0] if "/" in target else "."
            add_data.append((destination, dest_dir))
        return add_data

    # -------------------------------------------------------------- subprocess
    def _subprocess_env(self, deps_dir: Path, *, include_deps: bool) -> dict[str, str]:
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
        env["PIP_NO_INPUT"] = "1"
        if include_deps and deps_dir.exists():
            existing = env.get("PYTHONPATH", "")
            env["PYTHONPATH"] = str(deps_dir) + (os.pathsep + existing if existing else "")
        return env

    def _run_streaming(
        self,
        cmd: list[str],
        *,
        cwd: Path,
        env: dict[str, str],
        timeout: int,
        handle: Any,
        prefix: str,
        on_line: Callable[[str], None] | None = None,
    ) -> _RunResult:
        creationflags = 0
        popen_kwargs: dict[str, Any] = {}
        if IS_WINDOWS:
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
        else:
            popen_kwargs["start_new_session"] = True

        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=creationflags,
            **popen_kwargs,
        )
        timed_out = threading.Event()

        def _on_timeout() -> None:
            timed_out.set()
            self._kill_process_tree(proc)

        timer = threading.Timer(timeout, _on_timeout)
        timer.daemon = True
        timer.start()
        tail: deque[str] = deque(maxlen=80)
        try:
            assert proc.stdout is not None
            for raw_line in proc.stdout:
                line = raw_line.rstrip("\r\n")
                if not line.strip():
                    continue
                safe = self._sanitize_line(line, cwd)
                tail.append(safe)
                handle.log(f"[{prefix}] {safe}")
                if on_line is not None:
                    try:
                        on_line(safe)
                    except Exception:
                        pass
            returncode = proc.wait()
        finally:
            timer.cancel()
            if proc.stdout is not None:
                try:
                    proc.stdout.close()
                except Exception:
                    pass
            if proc.poll() is None:
                self._kill_process_tree(proc)
                try:
                    proc.wait(timeout=5)
                except Exception:
                    pass
        return _RunResult(returncode=returncode, timed_out=timed_out.is_set(), tail=list(tail))

    def _sanitize_line(self, line: str, job_dir: Path) -> str:
        text = line
        for path in {str(job_dir), str(job_dir.resolve())}:
            text = text.replace(path, "<job>")
        for path in {str(self.settings.work_root), str(self.settings.work_root.resolve())}:
            text = text.replace(path, "<work>")
        return text[:600]

    @staticmethod
    def _kill_process_tree(proc: subprocess.Popen[Any]) -> None:
        try:
            if IS_WINDOWS:
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=15,
                    check=False,
                )
            else:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    proc.kill()
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    # --------------------------------------------------------------- PyInstaller
    def _pyinstaller_command(
        self,
        *,
        dirs: dict[str, Path],
        entry: Path,
        options: BuildOptions,
        exe_name: str,
        has_deps: bool,
        hidden_imports: list[str],
        collect_all: list[str],
        add_data: list[tuple[Path, str]],
        icon_path: Path | None,
    ) -> list[str]:
        cmd: list[str] = [
            sys.executable, "-m", "PyInstaller",
            "--noconfirm",
            "--distpath", str(dirs["dist"]),
            "--workpath", str(dirs["build"]),
            "--specpath", str(dirs["spec"]),
            "--name", exe_name,
            "--paths", str(dirs["src"]),
        ]
        if options.clean:
            cmd.append("--clean")
        cmd.append("--onefile" if options.onefile else "--onedir")
        cmd.append("--console" if options.console else "--windowed")
        if options.optimize:
            cmd.extend(["--optimize", str(options.optimize)])
        if has_deps:
            cmd.extend(["--paths", str(dirs["deps"])])
        for module in hidden_imports:
            cmd.extend(["--hidden-import", module])
        for module in collect_all:
            cmd.extend(["--collect-all", module])
        for source, dest_dir in add_data:
            cmd.extend(["--add-data", f"{source}{os.pathsep}{dest_dir}"])
        if icon_path is not None:
            cmd.extend(["--icon", str(icon_path)])
        if IS_WINDOWS:
            version_file = dirs["spec"] / "version_info.txt"
            version_file.write_text(self._version_file_content(options, exe_name), encoding="ascii")
            cmd.extend(["--version-file", str(version_file)])
            if options.uac_admin:
                cmd.append("--uac-admin")
        cmd.append(str(entry))
        return cmd

    @staticmethod
    def _version_file_content(options: BuildOptions, exe_name: str) -> str:
        vi = options.version_info
        file_version = parse_version_number(vi.file_version, field_label="文件版本号")
        product_version = parse_version_number(vi.product_version or vi.file_version, field_label="产品版本号")
        product_name = vi.product_name or exe_name
        company = vi.company or "Py2EXE Online"
        description = vi.file_description or f"{product_name} executable"
        copyright_text = vi.copyright or f"Copyright (c) {time.gmtime().tm_year} {company}"
        file_version_text = vi.file_version
        product_version_text = vi.product_version or vi.file_version

        def s(value: str) -> str:
            # ASCII-only source so PyInstaller can read the file on any locale.
            return ascii(value)

        return (
            "# UTF-8\n"
            "VSVersionInfo(\n"
            "  ffi=FixedFileInfo(\n"
            f"    filevers={file_version!r},\n"
            f"    prodvers={product_version!r},\n"
            "    mask=0x3f,\n"
            "    flags=0x0,\n"
            "    OS=0x40004,\n"
            "    fileType=0x1,\n"
            "    subtype=0x0,\n"
            "    date=(0, 0)\n"
            "  ),\n"
            "  kids=[\n"
            "    StringFileInfo([\n"
            "      StringTable(\n"
            "        '040904B0',\n"
            "        [StringStruct('CompanyName', " + s(company) + "),\n"
            "         StringStruct('FileDescription', " + s(description) + "),\n"
            "         StringStruct('FileVersion', " + s(file_version_text) + "),\n"
            "         StringStruct('InternalName', " + s(exe_name) + "),\n"
            "         StringStruct('LegalCopyright', " + s(copyright_text) + "),\n"
            "         StringStruct('OriginalFilename', " + s(exe_name + ".exe") + "),\n"
            "         StringStruct('ProductName', " + s(product_name) + "),\n"
            "         StringStruct('ProductVersion', " + s(product_version_text) + ")])\n"
            "    ]),\n"
            "    VarFileInfo([VarStruct('Translation', [1033, 1200])])\n"
            "  ]\n"
            ")\n"
        )

    # ------------------------------------------------------------------ artifact
    @staticmethod
    def _collect_artifact(dist_dir: Path, job_dir: Path, options: BuildOptions) -> tuple[Path, str, str]:
        exe_name = options.exe_name
        if options.onefile:
            candidate = dist_dir / f"{exe_name}{'.exe' if IS_WINDOWS else ''}"
            if not candidate.is_file():
                files = [p.name for p in dist_dir.iterdir()] if dist_dir.exists() else []
                raise AppError(
                    "BUILD_FAILED",
                    "PyInstaller 未生成预期的可执行文件",
                    hint="请查看构建日志了解详情，或稍后重试。",
                    detail=f"expected={candidate.name}; dist={files}",
                    status_code=500,
                )
            # Move the artifact out of dist/ so intermediates can be removed.
            artifact = job_dir / candidate.name
            shutil.move(str(candidate), str(artifact))
            artifact_type = "exe" if IS_WINDOWS else "binary"
            return artifact, artifact.name, artifact_type

        folder = dist_dir / exe_name
        if not folder.is_dir():
            raise AppError(
                "BUILD_FAILED",
                "PyInstaller 未生成预期的输出目录",
                hint="请查看构建日志了解详情，或稍后重试。",
                status_code=500,
            )
        zip_path = job_dir / f"{exe_name}-{platform_name()}.zip"
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for file_path in sorted(folder.rglob("*")):
                if file_path.is_file():
                    archive.write(file_path, arcname=str(Path(exe_name) / file_path.relative_to(folder)))
        return zip_path, zip_path.name, "zip"

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    # ------------------------------------------------------------- error mapping
    @staticmethod
    def _pip_error(tail: list[str], requested: list[str]) -> AppError:
        text = "\n".join(tail)
        detail = "\n".join(tail[-25:])
        hint = "请检查依赖包名与版本号是否正确；若包名无误，可稍后重试或联系构建节点管理员。"

        match = re.search(r"No matching distribution found for ([^\s'\"]+)", text)
        if match:
            return AppError(
                "DEPENDENCY_INSTALL_FAILED",
                f"找不到可安装的依赖：{match.group(1)}",
                hint="请确认 PyPI 包名与版本号拼写正确，并确认该包提供适配当前 Python 版本的发行版。",
                detail=detail,
            )
        match = re.search(r"Could not find a version that satisfies the requirement ([^\s]+)", text)
        if match:
            return AppError(
                "DEPENDENCY_INSTALL_FAILED",
                f"找不到满足版本要求的依赖：{match.group(1)}",
                hint="请放宽版本限制，或确认该版本是否存在。",
                detail=detail,
            )
        if "Microsoft Visual C++" in text or "Failed building wheel for" in text or "error: command" in text:
            match = re.search(r"Failed building wheel for ([^\s]+)", text)
            name = match.group(1) if match else "某个依赖"
            return AppError(
                "DEPENDENCY_INSTALL_FAILED",
                f"依赖 {name} 编译失败",
                hint="该依赖在当前 Python 版本下没有预编译 wheel，且缺少 C/C++ 编译环境；请尝试更换版本或替代库。",
                detail=detail,
            )
        if re.search(r"ProxyError|SSLError|ConnectionError|ReadTimeoutError|NewConnectionError|Temporary failure in name resolution", text):
            return AppError(
                "DEPENDENCY_INSTALL_FAILED",
                "构建节点无法连接 PyPI 下载依赖",
                hint="可能是构建节点网络受限或 PyPI 暂时不可用，请稍后重试。",
                detail=detail,
            )
        if "Permission denied" in text or "Access is denied" in text:
            return AppError(
                "DEPENDENCY_INSTALL_FAILED",
                "依赖安装失败：构建节点文件权限不足",
                hint="请检查构建节点工作目录权限，或联系管理员。",
                detail=detail,
                status_code=500,
            )
        return AppError(
            "DEPENDENCY_INSTALL_FAILED",
            "依赖安装失败",
            hint=hint,
            detail=detail,
        )

    @staticmethod
    def _pyinstaller_error(tail: list[str], options: BuildOptions) -> AppError:
        text = "\n".join(tail)
        detail = "\n".join(tail[-25:])
        match = re.search(r"ModuleNotFoundError: No module named ['\"]([^'\"]+)['\"]", text)
        if match:
            module = match.group(1)
            return AppError(
                "MISSING_DEPENDENCY",
                f"缺少依赖模块：{module}",
                hint=f"请在“额外依赖”中填写对应的 PyPI 包名，或在“隐藏导入”中补充 {module} 后重试。",
                detail=detail,
            )
        if "RecursionError" in text:
            return AppError(
                "BUILD_FAILED",
                "PyInstaller 分析模块时递归层级过深",
                hint="依赖结构可能过于复杂或存在循环导入；请减少依赖或尝试添加对应的隐藏导入。",
                detail=detail,
                status_code=500,
            )
        if re.search(r"not a valid .ico|icon.*(invalid|error)|struct\.error", text, re.IGNORECASE):
            return AppError(
                "INVALID_ICON",
                "图标文件无法被 PyInstaller 处理",
                hint="请使用标准 Windows .ico 文件（建议包含 16/32/48/256 像素图像）后重试。",
                detail=detail,
            )
        if "MemoryError" in text or "Cannot allocate memory" in text:
            return AppError(
                "BUILD_FAILED",
                "构建节点内存不足",
                hint="请减少依赖数量（尤其是大型库），或稍后重试。",
                detail=detail,
                status_code=500,
            )
        if "No space left on device" in text or "There is not enough space on the disk" in text:
            return AppError(
                "BUILD_FAILED",
                "构建节点磁盘空间不足",
                hint="请联系构建节点管理员清理磁盘空间。",
                detail=detail,
                status_code=500,
            )
        return AppError(
            "BUILD_FAILED",
            "PyInstaller 打包失败",
            hint="请查看构建日志的最后几行定位原因；常见问题是代码导入了未安装的模块、缺少隐藏导入或依赖不兼容。",
            detail=detail,
            status_code=500,
        )
