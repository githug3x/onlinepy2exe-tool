from __future__ import annotations

import pytest

from app.errors import AppError
from app.security import (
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


def make_ico(size: int = 16) -> bytes:
    """Build a minimal, valid 32bpp .ico file."""
    pixels = b"\x40\x20\xf0\xff" * (size * size)
    and_mask_row = ((size + 31) // 32) * 4
    and_mask = b"\x00" * (and_mask_row * size)
    bitmap_header = (
        (40).to_bytes(4, "little")
        + size.to_bytes(4, "little", signed=True)
        + (size * 2).to_bytes(4, "little", signed=True)
        + (1).to_bytes(2, "little")
        + (32).to_bytes(2, "little")
        + (0).to_bytes(4, "little")
        + (0).to_bytes(4, "little")
        + (0).to_bytes(4, "little")
        + (0).to_bytes(4, "little")
        + (0).to_bytes(4, "little")
        + (0).to_bytes(4, "little")
    )
    image = bitmap_header + pixels + and_mask
    header = (0).to_bytes(2, "little") + (1).to_bytes(2, "little") + (1).to_bytes(2, "little")
    entry = (
        bytes([size if size < 256 else 0, size if size < 256 else 0, 0, 0])
        + (1).to_bytes(2, "little")
        + (32).to_bytes(2, "little")
        + len(image).to_bytes(4, "little")
        + (22).to_bytes(4, "little")
    )
    return header + entry + image


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("hello", "hello"),
        ("hello.exe", "hello"),
        ("  my app  ", "my app"),
        ("a/b:c*d?e", "a_b_c_d_e"),
        ("CON", "_CON"),
        ("nul.exe", "_nul"),
        ("...", "fallback"),
        ("", "fallback"),
    ],
)
def test_sanitize_exe_name(raw, expected):
    assert sanitize_exe_name(raw, fallback="fallback") == expected


def test_sanitize_exe_name_limits_length():
    name = sanitize_exe_name("a" * 200)
    assert len(name) <= 60


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("main.py", "main.py"),
        ("dir/sub/demo.pyw", "demo.py"),
        ("C:\\tmp\\my script.py", "my_script.py"),
        ("", "main.py"),
        ("...py", "main.py"),
    ],
)
def test_sanitize_source_filename(raw, expected):
    assert sanitize_source_filename(raw) == expected


def test_sanitize_source_filename_rejects_other_extensions():
    for name in ("notes.txt", "archive.zip", "program.exe"):
        with pytest.raises(AppError) as excinfo:
            sanitize_source_filename(name)
        assert excinfo.value.code == "UNSUPPORTED_FILE"


def test_validate_module_name():
    assert validate_module_name("requests") == "requests"
    assert validate_module_name("google.generativeai") == "google.generativeai"
    for bad in ("", "123abc", "a-b", "os;rm", "a b", "x" * 100, "__import__('os')"):
        with pytest.raises(AppError) as excinfo:
            validate_module_name(bad)
        assert excinfo.value.code == "INVALID_OPTIONS"


def test_validate_package_spec_accepts_common_specs():
    for spec in ("requests", "requests==2.32.3", "Pillow>=10,<12", "opencv-python", "torch==2.2.0+cpu", "uvicorn[standard]>=0.30"):
        assert validate_package_spec(spec) == spec.replace(" ", "")
    assert package_name_from_spec("Pillow>=10,<12") == "Pillow"
    assert normalize_dist_name("PyYAML") == "pyyaml"
    assert normalize_dist_name("scikit_learn") == "scikit-learn"


def test_validate_package_spec_rejects_unsafe_values():
    for bad in (
        "",
        "-r requirements.txt",
        "--index-url=http://evil",
        "git+https://github.com/x/y",
        "https://example.com/pkg.whl",
        "requests; rm -rf /",
        "../localpkg",
        "pkg @ https://example.com/pkg.whl",
        "requests==1.0 && calc",
    ):
        with pytest.raises(AppError) as excinfo:
            validate_package_spec(bad)
        assert excinfo.value.code == "INVALID_OPTIONS"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("config.json", "config.json"),
        ("./data/config.json", "data/config.json"),
        ("data\\sub\\file.txt", "data/sub/file.txt"),
        ("a//b.txt", "a/b.txt"),
    ],
)
def test_sanitize_data_path(raw, expected):
    assert sanitize_data_path(raw) == expected


@pytest.mark.parametrize(
    "bad",
    ["", "/etc/passwd", "C:\\Windows\\win.ini", "C:evil.txt", "../secret.txt", "a/../../b", "a/b:c.txt", "CON?x"],
)
def test_sanitize_data_path_rejects_unsafe(bad):
    with pytest.raises(AppError) as excinfo:
        sanitize_data_path(bad)
    assert excinfo.value.code == "INVALID_OPTIONS"


def test_validate_icon_accepts_valid_ico():
    data = make_ico()
    validate_icon_bytes(data, "app.ico", 1024 * 1024)


def test_validate_icon_rejects_wrong_format_and_corrupt_data():
    with pytest.raises(AppError) as excinfo:
        validate_icon_bytes(b"\x89PNG\r\n\x1a\n", "app.png", 1024)
    assert excinfo.value.code == "INVALID_ICON"

    with pytest.raises(AppError) as excinfo:
        validate_icon_bytes(b"not an icon", "app.ico", 1024)
    assert excinfo.value.code == "INVALID_ICON"

    with pytest.raises(AppError) as excinfo:
        validate_icon_bytes(make_ico(), "app.ico", 10)
    assert excinfo.value.code == "ICON_TOO_LARGE"


def test_parse_version_number():
    assert parse_version_number("1.2.3") == (1, 2, 3, 0)
    assert parse_version_number("") == (1, 0, 0, 0)
    assert parse_version_number("1.2.3.4") == (1, 2, 3, 4)
    for bad in ("v1.0", "1.2.3.4.5", "1.a", "99999", "1..2"):
        with pytest.raises(AppError) as excinfo:
            parse_version_number(bad)
        assert excinfo.value.code == "INVALID_OPTIONS"


def test_clean_short_text():
    assert clean_short_text("  Acme\x00 Corp\x1f  ", max_length=20) == "Acme Corp"
    assert len(clean_short_text("x" * 500, max_length=120)) == 120
