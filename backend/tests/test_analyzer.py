from __future__ import annotations

import ast

import pytest

from app.analyzer import analyze_tree, extract_import_candidates, validate_code
from app.errors import AppError


def analyze(code: str, name: str = "main.py"):
    _normalized, tree = validate_code(code, name)
    return analyze_tree(tree, name)


def test_valid_code_is_normalised():
    code = "\ufeffimport os\r\nprint('hi')\r\n"
    normalized, tree = validate_code(code, "demo.py")
    assert normalized == "import os\nprint('hi')\n"
    assert isinstance(tree, ast.Module)


def test_empty_code_rejected():
    with pytest.raises(AppError) as excinfo:
        validate_code("   \n", "main.py")
    assert excinfo.value.code == "INVALID_INPUT"


def test_code_size_limit():
    with pytest.raises(AppError) as excinfo:
        validate_code("print(1)\n" * 100, "main.py", max_bytes=64)
    assert excinfo.value.code == "CODE_TOO_LARGE"
    assert excinfo.value.status_code == 413


def test_invalid_syntax_reports_line_and_column():
    with pytest.raises(AppError) as excinfo:
        validate_code("x = 1\nif x\n    print(x)\n", "main.py")
    error = excinfo.value
    assert error.code == "SYNTAX_ERROR"
    assert error.line == 2
    assert error.column is not None
    assert "第 2 行" in error.message
    assert "冒号" in error.message or "语法" in error.message
    assert error.source_line == "if x"


def test_unclosed_bracket_message():
    with pytest.raises(AppError) as excinfo:
        validate_code("print('hello'\n", "main.py")
    error = excinfo.value
    assert error.code == "SYNTAX_ERROR"
    assert "括号未闭合" in error.message


def test_unterminated_string_message():
    with pytest.raises(AppError) as excinfo:
        validate_code("name = 'abc\nprint(name)\n", "main.py")
    assert "引号未闭合" in excinfo.value.message


def test_chinese_punctuation_message():
    with pytest.raises(AppError) as excinfo:
        validate_code("print('hi')\nprint（'x'）\n", "main.py")
    error = excinfo.value
    assert error.code == "SYNTAX_ERROR"
    assert error.line == 2
    assert "非法字符" in error.message


def test_unexpected_indent_message():
    with pytest.raises(AppError) as excinfo:
        validate_code("x = 1\n    y = 2\n", "main.py")
    assert "缩进" in excinfo.value.message


def test_return_outside_function_is_syntax_error():
    with pytest.raises(AppError) as excinfo:
        validate_code("return 1\n", "main.py")
    assert excinfo.value.code == "SYNTAX_ERROR"


def test_extract_import_candidates_handles_all_forms():
    code = (
        "import os, sys\n"
        "import numpy.linalg as la\n"
        "from PIL import Image\n"
        "from . import sibling\n"
        "def f():\n"
        "    import requests\n"
        "    importlib.import_module('bs4')\n"
        "    __import__('yaml')\n"
    )
    _normalized, tree = validate_code(code, "main.py")
    candidates = extract_import_candidates(tree)
    assert "os" in candidates and "sys" in candidates
    assert "numpy" in candidates and "numpy.linalg" in candidates
    assert "PIL" in candidates and "PIL.Image" in candidates
    assert "requests" in candidates
    assert "bs4" in candidates
    assert "yaml" in candidates
    assert "sibling" not in candidates


def test_dependency_detection_maps_common_imports():
    result = analyze(
        "import requests\n"
        "import numpy as np\n"
        "from PIL import Image\n"
        "import customtkinter as ctk\n"
        "from bs4 import BeautifulSoup\n"
        "import yaml\n"
    )
    packages = {dep.package: dep for dep in result.dependencies}
    assert set(packages) == {"requests", "numpy", "Pillow", "customtkinter", "beautifulsoup4", "PyYAML"}
    assert packages["Pillow"].modules == ("PIL",)
    assert packages["customtkinter"].collect_all is True
    assert packages["requests"].collect_all is False


def test_stdlib_and_local_imports_are_ignored():
    result = analyze("import os\nimport json\nimport myapp\nfrom myapp import helper\nimport main\n", "myapp.py")
    assert result.dependencies == []
    assert result.unmapped == []
    assert result.warnings == []


def test_unmapped_import_warns():
    result = analyze("import totally_unknown_package_xyz\nimport another_unknown.sub\n")
    assert result.dependencies == []
    assert set(result.unmapped) == {"totally_unknown_package_xyz", "another_unknown"}
    assert len(result.warnings) == 2


def test_google_generative_ai_mapping():
    result = analyze("from google import genai\n")
    assert [dep.package for dep in result.dependencies] == ["google-genai"]
    assert result.unmapped == []

    legacy = analyze("import google.generativeai as genai\n")
    assert [dep.package for dep in legacy.dependencies] == ["google-generativeai"]
    assert legacy.unmapped == []


def test_win32_mapping_groups_into_pywin32():
    result = analyze("import win32api\nimport win32con\nimport win32gui\n")
    assert [dep.package for dep in result.dependencies] == ["pywin32"]
    assert result.dependencies[0].modules == ("win32api",)


def test_heavy_and_special_libraries_produce_warnings_and_notes():
    result = analyze("import torch\nimport pytesseract\n")
    packages = {dep.package for dep in result.dependencies}
    assert packages == {"torch", "pytesseract"}
    assert any("体积较大" in warning for warning in result.warnings)
    assert any("Tesseract" in note for note in result.notes)


def test_duplicate_imports_deduplicated():
    result = analyze("import requests\nimport requests\nfrom requests import get\n")
    assert [dep.package for dep in result.dependencies] == ["requests"]
