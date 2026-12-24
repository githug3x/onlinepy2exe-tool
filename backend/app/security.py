"""Input sanitising and validation helpers.

The build node never passes user input to a shell. Names are normalised,
package specs are restricted to plain PEP 508 style names/versions, and data
file paths are confined to the job directory.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath

from .errors import AppError

_WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_UNSAFE_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WHITESPACE = re.compile(r"\s+")
_MODULE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")
_PACKAGE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_VERSION_SPEC_RE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}"
    r"(\[[A-Za-z0-9._,\s-]{1,80}\])?"
    r"(\s*(==|>=|<=|~=|!=|>|<)\s*[A-Za-z0-9][A-Za-z0-9.*+!_-]{0,40})?"
    r"(\s*,\s*(==|>=|<=|~=|!=|>|<)\s*[A-Za-z0-9][A-Za-z0-9.*+!_-]{0,40})*$"
)
_VERSION_NUMBER_RE = re.compile(r"^\d{1,4}(\.\d{1,4}){0,3}$")
_DATA_SEGMENT_UNSAFE = re.compile(r'[<>:"|?*\x00-\x1f]')


def sanitize_exe_name(raw: str | None, fallback: str = "app") -> str:
    """Return a safe Windows executable base name (without .exe)."""
    name = (raw or "").strip()
    if name.lower().endswith(".exe"):
        name = name[:-4]
    name = _UNSAFE_FILENAME_CHARS.sub("_", name)
    name = _WHITESPACE.sub(" ", name).strip(" .")
    if not name:
        name = fallback
    if name.upper() in _WINDOWS_RESERVED:
        name = f"_{name}"
    if len(name) > 60:
        name = name[:60].rstrip(" .")
    return name or fallback


def sanitize_source_filename(raw: str | None) -> str:
    """Normalise an uploaded source filename, keeping only a safe stem."""
    name = (raw or "").replace("\\", "/").split("/")[-1].strip()
    if not name:
        return "main.py"
    lower = name.lower()
    if lower.endswith(".py"):
        stem = name[:-3]
    elif lower.endswith(".pyw"):
        stem = name[:-4]
    else:
        raise AppError(
            "UNSUPPORTED_FILE",
            "仅支持上传 .py 或 .pyw 格式的 Python 源代码文件",
            hint="请检查文件扩展名，或直接将代码粘贴到编辑器中。",
            status_code=400,
        )
    stem = _UNSAFE_FILENAME_CHARS.sub("_", stem)
    stem = _WHITESPACE.sub("_", stem).strip(" ._") or "main"
    if stem.upper() in _WINDOWS_RESERVED:
        stem = f"_{stem}"
    if len(stem) > 60:
        stem = stem[:60].rstrip(" ._") or "main"
    return f"{stem}.py"


def validate_module_name(raw: str, *, field_label: str = "模块名") -> str:
    name = (raw or "").strip()
    if not name or len(name) > 80 or not _MODULE_RE.match(name):
        raise AppError(
            "INVALID_OPTIONS",
            f"{field_label}格式无效：{raw!r}",
            hint="模块名应类似 requests、PIL 或 package.submodule，只能包含字母、数字、下划线和点。",
        )
    return name


def validate_package_spec(raw: str) -> str:
    """Validate a single pip requirement (no URLs, paths or pip options)."""
    spec = _WHITESPACE.sub("", raw or "")
    if not spec:
        raise AppError("INVALID_OPTIONS", "额外依赖中存在空项")
    if spec.startswith("-") or len(spec) > 120 or not _VERSION_SPEC_RE.match(spec):
        raise AppError(
            "INVALID_OPTIONS",
            f"依赖包格式无效：{raw!r}",
            hint="请填写 PyPI 包名，可带版本号，例如 requests 或 requests==2.32.3；不支持 URL、本地路径或 pip 参数。",
        )
    return spec


def package_name_from_spec(spec: str) -> str:
    match = re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*", spec)
    return match.group(0) if match else spec


def normalize_dist_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def sanitize_data_path(raw: str) -> str:
    """Return a safe relative POSIX-style path for an extra data file."""
    text = (raw or "").strip().replace("\\", "/")
    if not text or len(text) > 160:
        raise AppError("INVALID_OPTIONS", f"附加数据目标路径无效：{raw!r}")
    if text.startswith("/") or re.match(r"^[A-Za-z]:", text):
        raise AppError(
            "INVALID_OPTIONS",
            f"附加数据目标路径必须是相对路径：{raw!r}",
            hint="例如 config.json 或 data/config.json。",
        )
    parts: list[str] = []
    for part in text.split("/"):
        if part in ("", "."):
            continue
        if part == ".." or _DATA_SEGMENT_UNSAFE.search(part) or part.endswith((" ", ".")):
            raise AppError(
                "INVALID_OPTIONS",
                f"附加数据目标路径包含非法片段：{raw!r}",
                hint="路径不能包含 ..、盘符或 Windows 非法字符。",
            )
        parts.append(part)
    if not parts:
        raise AppError("INVALID_OPTIONS", f"附加数据目标路径无效：{raw!r}")
    normalized = str(PurePosixPath(*parts))
    if len(normalized) > 160:
        raise AppError("INVALID_OPTIONS", "附加数据目标路径过长")
    return normalized


def validate_icon_bytes(data: bytes, filename: str, max_bytes: int) -> None:
    name = (filename or "").replace("\\", "/").split("/")[-1]
    if not name.lower().endswith(".ico"):
        raise AppError(
            "INVALID_ICON",
            "图标文件必须是 .ico 格式",
            hint="请上传 Windows 图标文件（.ico），建议包含 16/32/48/256 像素尺寸。",
        )
    if not data:
        raise AppError("INVALID_ICON", "图标文件为空")
    if len(data) > max_bytes:
        raise AppError(
            "ICON_TOO_LARGE",
            f"图标文件过大（上限 {max_bytes // 1024} KB）",
            hint="请压缩图标后重试。",
            status_code=413,
        )
    if len(data) < 6 or data[:4] != b"\x00\x00\x01\x00":
        raise AppError(
            "INVALID_ICON",
            "图标文件不是有效的 .ico 文件",
            hint="请使用图像工具将 PNG 转换为 .ico 格式后重新上传。",
        )


def parse_version_number(raw: str, *, field_label: str = "版本号") -> tuple[int, int, int, int]:
    text = (raw or "").strip()
    if not text:
        return (1, 0, 0, 0)
    if not _VERSION_NUMBER_RE.match(text):
        raise AppError(
            "INVALID_OPTIONS",
            f"{field_label}格式无效：{raw!r}",
            hint="版本号应为 1.0.0 或 1.2.3.4 这样的 1-4 段数字。",
        )
    parts = [int(p) for p in text.split(".")]
    if any(p > 65535 for p in parts):
        raise AppError("INVALID_OPTIONS", f"{field_label}的每一段不能超过 65535")
    parts += [0] * (4 - len(parts))
    return tuple(parts)  # type: ignore[return-value]


def clean_short_text(raw: str | None, *, max_length: int = 120) -> str:
    text = (raw or "").strip()
    text = "".join(ch for ch in text if ch >= " " and ch != "\x7f")
    return text[:max_length]
