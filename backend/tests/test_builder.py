from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.builder import BuildPipeline, IS_WINDOWS
from app.config import Settings
from app.errors import AppError
from app.models import BuildOptions, VersionInfo


@pytest.fixture()
def pipeline(tmp_path: Path) -> BuildPipeline:
    return BuildPipeline(Settings(work_root=tmp_path / "work"))


def test_version_file_is_valid_and_escapes_unicode(pipeline: BuildPipeline):
    options = BuildOptions(
        exe_name="demo",
        version_info=VersionInfo(
            file_version="2.3.4.5",
            product_version="2.3",
            company="示例科技",
            product_name="演示工具",
            file_description="A demo tool",
            copyright="Copyright (c) 2026 示例科技",
        ),
    )
    content = pipeline._version_file_content(options, "demo")
    # ASCII-only so PyInstaller can read it under any Windows code page.
    content.encode("ascii")

    captured: dict = {}

    class VSVersionInfo:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    namespace = {
        "VSVersionInfo": VSVersionInfo,
        "FixedFileInfo": lambda **kw: kw,
        "StringFileInfo": lambda kids: ("StringFileInfo", kids),
        "StringTable": lambda lang, items: (lang, items),
        "StringStruct": lambda key, value: (key, value),
        "VarFileInfo": lambda kids: kids,
        "VarStruct": lambda key, value: (key, value),
    }
    exec(content, namespace)
    assert captured["ffi"]["filevers"] == (2, 3, 4, 5)
    assert captured["ffi"]["prodvers"] == (2, 3, 0, 0)
    strings = dict(captured["kids"][0][1][0][1])
    assert strings["CompanyName"] == "示例科技"
    assert strings["ProductName"] == "演示工具"
    assert strings["OriginalFilename"] == "demo.exe"
    assert strings["FileVersion"] == "2.3.4.5"


def test_pyinstaller_command_includes_all_options(pipeline: BuildPipeline, tmp_path: Path):
    dirs = {
        "src": tmp_path / "src",
        "deps": tmp_path / "deps",
        "dist": tmp_path / "dist",
        "build": tmp_path / "build",
        "spec": tmp_path / "spec",
        "assets": tmp_path / "assets",
    }
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    entry = dirs["src"] / "main.py"
    entry.write_text("print('hi')\n", encoding="utf-8")
    data = tmp_path / "config.json"
    data.write_text("{}", encoding="utf-8")
    icon = tmp_path / "icon.ico"
    icon.write_bytes(b"\x00\x00\x01\x00")
    options = BuildOptions(
        exe_name="my-tool",
        onefile=False,
        console=False,
        clean=True,
        uac_admin=True,
        optimize=2,
        hidden_imports=["pkg.sub"],
        collect_all=["customtkinter"],
    )
    cmd = pipeline._pyinstaller_command(
        dirs=dirs,
        entry=entry,
        options=options,
        exe_name="my-tool",
        has_deps=True,
        hidden_imports=["pkg.sub"],
        collect_all=["customtkinter"],
        add_data=[(data, ".")],
        icon_path=icon,
    )
    assert cmd[:3] == [__import__("sys").executable, "-m", "PyInstaller"]
    assert "--noconfirm" in cmd
    assert "--clean" in cmd
    assert "--onedir" in cmd and "--onefile" not in cmd
    assert "--windowed" in cmd and "--console" not in cmd
    assert ["--optimize", "2"] == cmd[cmd.index("--optimize") : cmd.index("--optimize") + 2]
    assert "--paths" in cmd
    assert cmd[cmd.index("--name") + 1] == "my-tool"
    assert ["--hidden-import", "pkg.sub"] == cmd[cmd.index("--hidden-import") : cmd.index("--hidden-import") + 2]
    assert ["--collect-all", "customtkinter"] == cmd[cmd.index("--collect-all") : cmd.index("--collect-all") + 2]
    add_data_value = cmd[cmd.index("--add-data") + 1]
    assert add_data_value == f"{data}{os.pathsep}."
    assert cmd[cmd.index("--icon") + 1] == str(icon)
    assert cmd[-1] == str(entry)
    if IS_WINDOWS:
        assert "--version-file" in cmd
        assert "--uac-admin" in cmd
    else:
        assert "--version-file" not in cmd
        assert "--uac-admin" not in cmd


def test_pip_error_mapping_for_missing_package(pipeline: BuildPipeline):
    error = pipeline._pip_error(
        ["ERROR: Could not find a version that satisfies the requirement fake-pkg==9.9.9 (from versions: none)",
         "ERROR: No matching distribution found for fake-pkg==9.9.9"],
        ["fake-pkg==9.9.9"],
    )
    assert isinstance(error, AppError)
    assert error.code == "DEPENDENCY_INSTALL_FAILED"
    assert "fake-pkg==9.9.9" in error.message
    assert "找不到" in error.message
    assert "No matching distribution" in error.detail


def test_pip_error_mapping_for_network(pipeline: BuildPipeline):
    error = pipeline._pip_error(
        ["WARNING: Retrying ... ConnectionError: HTTPSConnectionPool ... ReadTimeoutError"],
        ["requests"],
    )
    assert "无法连接 PyPI" in error.message


def test_pip_error_mapping_for_compiler(pipeline: BuildPipeline):
    error = pipeline._pip_error(
        ["error: Microsoft Visual C++ 14.0 or greater is required.",
         "ERROR: Failed building wheel for pyaudio"],
        ["PyAudio"],
    )
    assert "编译失败" in error.message
    assert "pyaudio" in error.message
    assert "C/C++" in error.hint


def test_pyinstaller_error_mapping_for_missing_module(pipeline: BuildPipeline):
    error = pipeline._pyinstaller_error(
        ["ModuleNotFoundError: No module named 'some_missing_lib'"],
        BuildOptions(),
    )
    assert error.code == "MISSING_DEPENDENCY"
    assert "some_missing_lib" in error.message
    assert "额外依赖" in error.hint


def test_pyinstaller_error_mapping_for_generic_failure(pipeline: BuildPipeline):
    error = pipeline._pyinstaller_error(["Traceback ...", "OSError: boom"], BuildOptions())
    assert error.code == "BUILD_FAILED"
    assert "PyInstaller 打包失败" in error.message


def test_normalize_options_sanitizes_name_and_version(pipeline: BuildPipeline):
    options = BuildOptions(
        exe_name="../../evil name",
        version_info=VersionInfo(file_version="1.2.3", product_version="", company="  Acme\x00  "),
    )
    normalized = pipeline._normalize_options(options, "my script.py")
    assert "/" not in normalized.exe_name and "\\" not in normalized.exe_name
    assert normalized.version_info.product_version == "1.2.3"
    assert normalized.version_info.company == "Acme"


def test_normalize_options_invalid_version(pipeline: BuildPipeline):
    options = BuildOptions(version_info=VersionInfo(file_version="not-a-version"))
    with pytest.raises(AppError) as excinfo:
        pipeline._normalize_options(options, "main.py")
    assert excinfo.value.code == "INVALID_OPTIONS"
