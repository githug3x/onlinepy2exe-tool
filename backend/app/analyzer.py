"""Static analysis of user code: syntax validation and dependency detection.

Only the standard ``ast`` module is used, so user code is never imported or
executed on the build node during analysis.
"""

from __future__ import annotations

import ast
import re
import sys
from dataclasses import dataclass, field

from .errors import AppError
from .security import normalize_dist_name

STDLIB_MODULES: frozenset[str] = frozenset(sys.stdlib_module_names) | frozenset(sys.builtin_module_names)


@dataclass(frozen=True)
class LibrarySpec:
    """Maps importable module names to a PyPI distribution."""

    module: str
    package: str
    imports: tuple[str, ...]
    collect_all: bool = False
    heavy: bool = False
    note: str = ""


LIBRARIES: tuple[LibrarySpec, ...] = (
    # Imaging / documents
    LibrarySpec("PIL", "Pillow", ("PIL",)),
    LibrarySpec("cv2", "opencv-python", ("cv2",)),
    LibrarySpec("skimage", "scikit-image", ("skimage",)),
    LibrarySpec("fitz", "PyMuPDF", ("fitz", "pymupdf")),
    LibrarySpec("pypdf", "pypdf", ("pypdf",)),
    LibrarySpec("PyPDF2", "PyPDF2", ("PyPDF2",)),
    LibrarySpec("pdfplumber", "pdfplumber", ("pdfplumber",)),
    LibrarySpec("reportlab", "reportlab", ("reportlab",)),
    LibrarySpec("docx", "python-docx", ("docx",)),
    LibrarySpec("pptx", "python-pptx", ("pptx",)),
    LibrarySpec("openpyxl", "openpyxl", ("openpyxl",)),
    LibrarySpec("xlrd", "xlrd", ("xlrd",)),
    LibrarySpec("xlsxwriter", "XlsxWriter", ("xlsxwriter",)),
    LibrarySpec("xlwt", "xlwt", ("xlwt",)),
    LibrarySpec("qrcode", "qrcode", ("qrcode",)),
    LibrarySpec("barcode", "python-barcode", ("barcode",)),
    LibrarySpec("pytesseract", "pytesseract", ("pytesseract",), note="pytesseract 需要系统安装 Tesseract-OCR，打包不会包含该外部程序。"),
    # Data / science
    LibrarySpec("numpy", "numpy", ("numpy",)),
    LibrarySpec("pandas", "pandas", ("pandas",), heavy=True),
    LibrarySpec("scipy", "scipy", ("scipy",), heavy=True),
    LibrarySpec("matplotlib", "matplotlib", ("matplotlib", "pylab")),
    LibrarySpec("seaborn", "seaborn", ("seaborn",)),
    LibrarySpec("plotly", "plotly", ("plotly",)),
    LibrarySpec("polars", "polars", ("polars",), heavy=True),
    LibrarySpec("duckdb", "duckdb", ("duckdb",), heavy=True),
    LibrarySpec("networkx", "networkx", ("networkx",)),
    LibrarySpec("sympy", "sympy", ("sympy",), heavy=True),
    LibrarySpec("statsmodels", "statsmodels", ("statsmodels",), heavy=True),
    LibrarySpec("sklearn", "scikit-learn", ("sklearn",), heavy=True),
    LibrarySpec("xgboost", "xgboost", ("xgboost",), heavy=True),
    LibrarySpec("lightgbm", "lightgbm", ("lightgbm",), heavy=True),
    # Web / networking
    LibrarySpec("requests", "requests", ("requests",)),
    LibrarySpec("httpx", "httpx", ("httpx",)),
    LibrarySpec("aiohttp", "aiohttp", ("aiohttp",)),
    LibrarySpec("urllib3", "urllib3", ("urllib3",)),
    LibrarySpec("websockets", "websockets", ("websockets",)),
    LibrarySpec("websocket", "websocket-client", ("websocket",)),
    LibrarySpec("socketio", "python-socketio", ("socketio",)),
    LibrarySpec("flask", "Flask", ("flask",)),
    LibrarySpec("fastapi", "fastapi", ("fastapi",)),
    LibrarySpec("uvicorn", "uvicorn", ("uvicorn",)),
    LibrarySpec("django", "Django", ("django",), heavy=True),
    LibrarySpec("jinja2", "Jinja2", ("jinja2",)),
    LibrarySpec("sqlalchemy", "SQLAlchemy", ("sqlalchemy",)),
    LibrarySpec("pydantic", "pydantic", ("pydantic",)),
    LibrarySpec("pymongo", "pymongo", ("pymongo", "bson")),
    LibrarySpec("redis", "redis", ("redis",)),
    LibrarySpec("psycopg2", "psycopg2-binary", ("psycopg2",)),
    LibrarySpec("pymysql", "PyMySQL", ("pymysql",)),
    LibrarySpec("mysql", "mysql-connector-python", ("mysql",)),
    LibrarySpec("zmq", "pyzmq", ("zmq",)),
    LibrarySpec("grpc", "grpcio", ("grpc",)),
    LibrarySpec("paramiko", "paramiko", ("paramiko",)),
    LibrarySpec("scapy", "scapy", ("scapy",), heavy=True),
    # GUI
    LibrarySpec("tkinter", "tkinter", (), note="tkinter 随 Python 标准库提供，无需安装。"),
    LibrarySpec("customtkinter", "customtkinter", ("customtkinter",), collect_all=True),
    LibrarySpec("ttkbootstrap", "ttkbootstrap", ("ttkbootstrap",), collect_all=True),
    LibrarySpec("PyQt5", "PyQt5", ("PyQt5",), heavy=True),
    LibrarySpec("PyQt6", "PyQt6", ("PyQt6",), heavy=True),
    LibrarySpec("PySide2", "PySide2", ("PySide2",), heavy=True),
    LibrarySpec("PySide6", "PySide6", ("PySide6",), heavy=True),
    LibrarySpec("wx", "wxPython", ("wx",), heavy=True),
    LibrarySpec("kivy", "Kivy", ("kivy",), heavy=True),
    LibrarySpec("pygame", "pygame", ("pygame",)),
    LibrarySpec("pyglet", "pyglet", ("pyglet",)),
    LibrarySpec("arcade", "arcade", ("arcade",), heavy=True),
    LibrarySpec("pyautogui", "pyautogui", ("pyautogui",)),
    LibrarySpec("pynput", "pynput", ("pynput",)),
    LibrarySpec("keyboard", "keyboard", ("keyboard",)),
    LibrarySpec("mouse", "mouse", ("mouse",)),
    LibrarySpec("pyperclip", "pyperclip", ("pyperclip",)),
    LibrarySpec("comtypes", "comtypes", ("comtypes",)),
    LibrarySpec("pywinauto", "pywinauto", ("pywinauto",)),
    # Audio / video
    LibrarySpec("pygame", "pygame", ("pygame",)),
    LibrarySpec("sounddevice", "sounddevice", ("sounddevice",)),
    LibrarySpec("pyaudio", "PyAudio", ("pyaudio",)),
    LibrarySpec("soundfile", "soundfile", ("soundfile",)),
    LibrarySpec("pydub", "pydub", ("pydub",)),
    LibrarySpec("mutagen", "mutagen", ("mutagen",)),
    LibrarySpec("moviepy", "moviepy", ("moviepy",)),
    LibrarySpec("imageio", "imageio", ("imageio",)),
    LibrarySpec("pyttsx3", "pyttsx3", ("pyttsx3",)),
    LibrarySpec("speech_recognition", "SpeechRecognition", ("speech_recognition",)),
    # Security / auth
    LibrarySpec("cryptography", "cryptography", ("cryptography",)),
    LibrarySpec("Crypto", "pycryptodome", ("Crypto",)),
    LibrarySpec("Cryptodome", "pycryptodomex", ("Cryptodome",)),
    LibrarySpec("nacl", "PyNaCl", ("nacl",)),
    LibrarySpec("jwt", "PyJWT", ("jwt",)),
    LibrarySpec("jose", "python-jose", ("jose",)),
    LibrarySpec("passlib", "passlib", ("passlib",)),
    LibrarySpec("bcrypt", "bcrypt", ("bcrypt",)),
    LibrarySpec("yaml", "PyYAML", ("yaml",)),
    LibrarySpec("bs4", "beautifulsoup4", ("bs4",)),
    LibrarySpec("lxml", "lxml", ("lxml",)),
    LibrarySpec("dotenv", "python-dotenv", ("dotenv",)),
    LibrarySpec("dateutil", "python-dateutil", ("dateutil",)),
    LibrarySpec("faker", "Faker", ("faker",)),
    # Windows automation
    LibrarySpec(
        "win32api",
        "pywin32",
        (
            "win32api", "win32con", "win32gui", "win32com", "win32process",
            "win32event", "win32file", "win32clipboard", "win32ui", "win32print",
            "pythoncom", "pywintypes", "winerror",
        ),
    ),
    LibrarySpec("serial", "pyserial", ("serial",)),
    LibrarySpec("usb", "pyusb", ("usb",)),
    LibrarySpec("psutil", "psutil", ("psutil",)),
    LibrarySpec("GPUtil", "gputil", ("GPUtil",)),
    LibrarySpec("watchdog", "watchdog", ("watchdog",)),
    LibrarySpec("magic", "python-magic", ("magic",)),
    # CLI / utilities
    LibrarySpec("rich", "rich", ("rich",)),
    LibrarySpec("tqdm", "tqdm", ("tqdm",)),
    LibrarySpec("click", "click", ("click",)),
    LibrarySpec("typer", "typer", ("typer",)),
    LibrarySpec("colorama", "colorama", ("colorama",)),
    LibrarySpec("tabulate", "tabulate", ("tabulate",)),
    LibrarySpec("loguru", "loguru", ("loguru",)),
    LibrarySpec("schedule", "schedule", ("schedule",)),
    LibrarySpec("emoji", "emoji", ("emoji",)),
    LibrarySpec("jieba", "jieba", ("jieba",)),
    LibrarySpec("pypinyin", "pypinyin", ("pypinyin",)),
    LibrarySpec("setuptools", "setuptools", ("setuptools", "pkg_resources")),
    # AI / ML
    LibrarySpec("openai", "openai", ("openai",)),
    LibrarySpec("anthropic", "anthropic", ("anthropic",)),
    LibrarySpec("google.generativeai", "google-generativeai", ("google.generativeai",)),
    LibrarySpec("google.genai", "google-genai", ("google.genai",)),
    LibrarySpec("transformers", "transformers", ("transformers",), heavy=True),
    LibrarySpec("torch", "torch", ("torch",), heavy=True),
    LibrarySpec("tensorflow", "tensorflow", ("tensorflow",), heavy=True),
    LibrarySpec("keras", "keras", ("keras",), heavy=True),
    LibrarySpec("nltk", "nltk", ("nltk",), heavy=True),
    LibrarySpec("spacy", "spacy", ("spacy",), heavy=True),
    LibrarySpec("gensim", "gensim", ("gensim",), heavy=True),
    # Browser automation (browsers themselves are external)
    LibrarySpec("selenium", "selenium", ("selenium",), note="selenium 需要外部浏览器与对应 WebDriver，打包不会包含浏览器本体。"),
    LibrarySpec("playwright", "playwright", ("playwright",), heavy=True, note="playwright 需要额外执行浏览器安装，打包不会包含浏览器内核。"),
    # Misc
    LibrarySpec("six", "six", ("six",)),
    LibrarySpec("requests_toolbelt", "requests-toolbelt", ("requests_toolbelt",)),
    LibrarySpec("multipart", "python-multipart", ("multipart",)),
    LibrarySpec("cachetools", "cachetools", ("cachetools",)),
    LibrarySpec("tenacity", "tenacity", ("tenacity",)),
    LibrarySpec("attr", "attrs", ("attr", "attrs")),
    LibrarySpec("pkg_resources", "setuptools", ("pkg_resources",)),
)

# Build lookup tables from the catalogue above.
IMPORT_TO_LIBRARY: dict[str, LibrarySpec] = {}
for _spec in LIBRARIES:
    for _imp in _spec.imports:
        IMPORT_TO_LIBRARY.setdefault(_imp, _spec)


@dataclass
class Dependency:
    package: str
    modules: tuple[str, ...]
    collect_all: bool = False
    heavy: bool = False
    note: str = ""


@dataclass
class AnalysisResult:
    candidates: list[str] = field(default_factory=list)
    dependencies: list[Dependency] = field(default_factory=list)
    unmapped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _module_available(module: str) -> bool:
    """Return True when *module* can be resolved in the current interpreter."""
    import importlib.util

    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ModuleNotFoundError, ValueError, AttributeError):
        return False


def _add_with_parents(target: list[str], name: str) -> None:
    parts = [p for p in name.split(".") if p]
    for i in range(len(parts), 0, -1):
        candidate = ".".join(parts[:i])
        if candidate not in target:
            target.append(candidate)


def extract_import_candidates(tree: ast.AST) -> list[str]:
    """Collect imported module names, including literal dynamic imports."""
    found: list[str] = []

    def add(name: str) -> None:
        if name and name not in found:
            found.append(name)

    def add_dotted(name: str) -> None:
        parts = [p for p in name.split(".") if p]
        for i in range(len(parts), 0, -1):
            candidate = ".".join(parts[:i])
            if candidate not in found:
                found.append(candidate)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                add_dotted(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                continue  # relative import; single-file projects cannot resolve it
            module = node.module or ""
            if not module:
                continue
            add_dotted(module)
            for alias in node.names:
                if alias.name and alias.name != "*":
                    add(f"{module}.{alias.name}")
        elif isinstance(node, ast.Call):
            func = node.func
            is_dynamic = False
            if isinstance(func, ast.Name) and func.id == "__import__":
                is_dynamic = True
            elif isinstance(func, ast.Attribute) and func.attr == "import_module":
                is_dynamic = True
            if is_dynamic and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    add_dotted(first.value)
    return found


def _local_module_names(source_name: str) -> set[str]:
    stem = source_name.rsplit(".", 1)[0]
    return {stem, "main", "__main__"}


def analyze_tree(tree: ast.AST, source_name: str = "main.py") -> AnalysisResult:
    candidates = extract_import_candidates(tree)
    local_names = _local_module_names(source_name)
    result = AnalysisResult(candidates=candidates)

    by_package: dict[str, Dependency] = {}
    covered_roots: set[str] = set()
    unmapped_roots: list[str] = []

    for candidate in candidates:
        root = candidate.split(".", 1)[0]
        if root in STDLIB_MODULES or root in local_names or root.startswith("_"):
            continue
        spec = IMPORT_TO_LIBRARY.get(candidate)
        if spec is None:
            # A dotted candidate such as google.generativeai may be mapped while
            # its root (google) is a namespace package; try parents as well.
            parent = candidate
            while "." in parent:
                parent = parent.rsplit(".", 1)[0]
                spec = IMPORT_TO_LIBRARY.get(parent)
                if spec is not None:
                    break
        if spec is not None:
            key = normalize_dist_name(spec.package)
            dep = by_package.get(key)
            if dep is None:
                dep = Dependency(
                    package=spec.package,
                    modules=(spec.module,),
                    collect_all=spec.collect_all,
                    heavy=spec.heavy,
                    note=spec.note,
                )
                by_package[key] = dep
            elif spec.module not in dep.modules:
                dep.modules = (*dep.modules, spec.module)
            covered_roots.add(root)
            if spec.module and "." in spec.module:
                covered_roots.add(spec.module)
        elif root not in unmapped_roots and not any(
            c.startswith(root + ".") and c in IMPORT_TO_LIBRARY for c in candidates
        ):
            unmapped_roots.append(root)

    result.dependencies = list(by_package.values())
    result.unmapped = unmapped_roots

    for dep in result.dependencies:
        if dep.note:
            result.notes.append(dep.note)
        if dep.heavy:
            result.warnings.append(
                f"依赖 {dep.package} 体积较大，构建时间可能明显延长，生成的程序也会更大。"
            )
    for module in result.unmapped:
        result.warnings.append(
            f"无法自动识别模块 {module} 对应的 PyPI 包；如为第三方库，请在“额外依赖”中手动填写包名。"
        )
    return result


def _friendly_syntax_message(exc: SyntaxError) -> str:
    raw = exc.msg or "invalid syntax"
    lower = raw.lower()

    char_match = re.search(r"invalid character '(.)'", raw)
    if char_match:
        ch = char_match.group(1)
        return f"包含非法字符 “{ch}”，请检查是否误用了中文标点或不可见字符"

    if "non-printable character" in lower:
        return "包含不可打印字符，请检查是否混入了全角空格或其他特殊字符"
    if "unterminated triple-quoted string" in lower:
        return "三引号字符串未闭合，请检查是否缺少结尾的 \"\"\" 或 '''"
    if "unterminated string literal" in lower:
        return "字符串引号未闭合，请检查该行或上一行的引号是否成对"
    if "was never closed" in lower:
        bracket = "'('" if "(" in raw else "'['" if "[" in raw else "'{'"
        return f"括号未闭合，缺少与 {bracket} 配对的右括号"
    if "does not match opening parenthesis" in lower:
        return "括号类型不匹配，请检查 ()、[]、{} 是否成对"
    if "expected an indented block" in lower:
        return "缺少缩进：冒号后的代码块需要缩进"
    if "unexpected indent" in lower:
        return "意外的缩进：该行不需要缩进，或与上一行缩进不一致"
    if "unindent does not match" in lower:
        return "缩进不一致：该行的缩进量没有与任何外层代码块对齐"
    if "expected ':'" in lower:
        return "缺少冒号：if / for / def / class 等语句末尾需要 ':'"
    if "cannot assign to" in lower:
        return "赋值目标无效：不能给字面量、关键字或表达式结果赋值"
    if "invalid syntax" in lower:
        return "语法错误：请检查该行附近的括号、引号、冒号或缩进"
    return f"语法错误：{raw}"


def _syntax_error(exc: SyntaxError, code: str) -> AppError:
    lineno = exc.lineno or 1
    offset = exc.offset or 1
    lines = code.split("\n")
    source_line = lines[lineno - 1] if 1 <= lineno <= len(lines) else ""
    friendly = _friendly_syntax_message(exc)
    message = f"第 {lineno} 行{friendly}"
    return AppError(
        "SYNTAX_ERROR",
        message,
        hint="请修正标注行附近的代码后重新提交。",
        detail=f"SyntaxError: {exc.msg or 'invalid syntax'} (line {lineno}, column {offset})",
        status_code=400,
        line=lineno,
        column=offset,
        source_line=source_line[:300],
    )


def validate_code(code: str, filename: str = "main.py", *, max_bytes: int | None = None) -> tuple[str, ast.Module]:
    """Validate source text and return normalised code plus its AST."""
    if not isinstance(code, str) or not code.strip():
        raise AppError(
            "INVALID_INPUT",
            "代码内容为空",
            hint="请在编辑器中粘贴 Python 代码，或上传 .py 文件。",
        )
    if "\x00" in code:
        raise AppError("INVALID_INPUT", "代码包含空字节，可能是二进制文件而非 Python 源码")
    if max_bytes is not None and len(code.encode("utf-8")) > max_bytes:
        raise AppError(
            "CODE_TOO_LARGE",
            f"代码大小超过上限（{max_bytes // 1024} KB）",
            hint="请精简代码或拆分项目后分次转换。",
            status_code=413,
        )
    normalized = code.replace("\r\n", "\n").replace("\r", "\n")
    if normalized.startswith("\ufeff"):
        normalized = normalized[1:]
    try:
        tree = ast.parse(normalized, filename=filename)
        compile(tree, filename, "exec")
    except SyntaxError as exc:
        raise _syntax_error(exc, normalized) from exc
    except ValueError as exc:
        raise AppError(
            "SYNTAX_ERROR",
            f"代码无法解析：{exc}",
            hint="请检查是否包含空字节或非法字符。",
        ) from exc
    return normalized, tree
