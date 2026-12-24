/* Py2EXE Online frontend application */
(() => {
  "use strict";

  // ------------------------------------------------------------------ constants
  const STORAGE = {
    apiBase: "py2exe.apiBase",
    options: "py2exe.options.v1",
  };

  const DEFAULT_LIMITS = {
    max_code_bytes: 262144,
    max_data_files: 8,
    max_data_file_bytes: 2097152,
    max_data_total_bytes: 6291456,
    max_icon_bytes: 524288,
    max_artifact_bytes: 536870912,
    max_dependencies: 20,
    max_extra_packages: 10,
    max_hidden_imports: 30,
    max_collect_all: 15,
    job_ttl_seconds: 3600,
    max_active_jobs_per_ip: 2,
    max_concurrent_builds: 1,
    build_timeout_seconds: 420,
    rate_limit_jobs: 15,
  };

  const SAMPLE_CODE = `"""Py2EXE Online 示例：读取内置配置并输出系统信息。"""

import json
import os
import platform
import sys


def resource_path(relative_path):
    """兼容单文件模式（sys._MEIPASS）与文件夹模式。"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative_path)


def main():
    print("=" * 46)
    print("  Hello from Py2EXE Online!")
    print("=" * 46)
    print(f"Python : {sys.version.split()[0]}")
    print(f"系统   : {platform.system()} {platform.release()}")

    config_file = resource_path("config.json")
    if os.path.exists(config_file):
        with open(config_file, "r", encoding="utf-8") as fh:
            config = json.load(fh)
        print(f"配置   : {config.get('message', '（无 message 字段）')}")
    else:
        print("配置   : 未找到 config.json，可在“附加数据文件”中添加")

    print("按回车键退出...")
    try:
        input()
    except (EOFError, KeyboardInterrupt):
        pass


if __name__ == "__main__":
    main()
`;

  const PREVIEW_MAP = {
    requests: "requests", httpx: "httpx", aiohttp: "aiohttp", flask: "Flask", fastapi: "fastapi",
    django: "Django", jinja2: "Jinja2", sqlalchemy: "SQLAlchemy", pydantic: "pydantic",
    PIL: "Pillow", cv2: "opencv-python", skimage: "scikit-image", fitz: "PyMuPDF", pypdf: "pypdf",
    PyPDF2: "PyPDF2", pdfplumber: "pdfplumber", reportlab: "reportlab", docx: "python-docx",
    pptx: "python-pptx", openpyxl: "openpyxl", xlrd: "xlrd", xlsxwriter: "XlsxWriter",
    numpy: "numpy", pandas: "pandas", scipy: "scipy", matplotlib: "matplotlib", seaborn: "seaborn",
    plotly: "plotly", sklearn: "scikit-learn", statsmodels: "statsmodels", sympy: "sympy",
    networkx: "networkx", xgboost: "xgboost", lightgbm: "lightgbm", polars: "polars", duckdb: "duckdb",
    customtkinter: "customtkinter", ttkbootstrap: "ttkbootstrap", PyQt5: "PyQt5", PyQt6: "PyQt6",
    PySide2: "PySide2", PySide6: "PySide6", wx: "wxPython", kivy: "Kivy", pygame: "pygame",
    pyglet: "pyglet", pyautogui: "pyautogui", pynput: "pynput", keyboard: "keyboard", mouse: "mouse",
    pyperclip: "pyperclip", comtypes: "comtypes", pywinauto: "pywinauto",
    sounddevice: "sounddevice", pyaudio: "PyAudio", soundfile: "soundfile", pydub: "pydub",
    mutagen: "mutagen", moviepy: "moviepy", imageio: "imageio", pyttsx3: "pyttsx3",
    speech_recognition: "SpeechRecognition", cryptography: "cryptography", Crypto: "pycryptodome",
    Cryptodome: "pycryptodomex", nacl: "PyNaCl", jwt: "PyJWT", jose: "python-jose", passlib: "passlib",
    bcrypt: "bcrypt", yaml: "PyYAML", bs4: "beautifulsoup4", lxml: "lxml", dotenv: "python-dotenv",
    dateutil: "python-dateutil", faker: "Faker", win32api: "pywin32", win32con: "pywin32",
    win32gui: "pywin32", win32com: "pywin32", pythoncom: "pywin32", pywintypes: "pywin32",
    serial: "pyserial", usb: "pyusb", psutil: "psutil", GPUtil: "gputil", watchdog: "watchdog",
    magic: "python-magic", rich: "rich", tqdm: "tqdm", click: "click", typer: "typer",
    colorama: "colorama", tabulate: "tabulate", loguru: "loguru", schedule: "schedule",
    emoji: "emoji", jieba: "jieba", pypinyin: "pypinyin", six: "six", setuptools: "setuptools",
    pkg_resources: "setuptools", openai: "openai", anthropic: "anthropic",
    transformers: "transformers", torch: "torch", tensorflow: "tensorflow", keras: "keras",
    nltk: "nltk", spacy: "spacy", gensim: "gensim", selenium: "selenium", playwright: "playwright",
    zmq: "pyzmq", grpc: "grpcio", paramiko: "paramiko", scapy: "scapy", qrcode: "qrcode",
    barcode: "python-barcode", pymongo: "pymongo", redis: "redis", psycopg2: "psycopg2-binary",
    pymysql: "PyMySQL", mysql: "mysql-connector-python",
  };
  const PREVIEW_COLLECT_ALL = new Set(["customtkinter", "ttkbootstrap"]);
  const PREVIEW_HEAVY = new Set(["torch", "tensorflow", "keras", "transformers", "pandas", "scipy", "scikit-learn", "sympy", "statsmodels", "spacy", "nltk", "xgboost", "lightgbm", "playwright", "django", "PyQt5", "PyQt6", "PySide2", "PySide6", "wxPython", "kivy", "arcade", "polars", "duckdb", "scapy", "gensim", "moviepy"]);
  const STDLIB_PREVIEW = new Set([
    "abc", "argparse", "array", "asyncio", "base64", "bisect", "calendar", "codecs", "collections",
    "concurrent", "contextlib", "copy", "csv", "ctypes", "dataclasses", "datetime", "decimal", "difflib",
    "email", "enum", "filecmp", "fnmatch", "fractions", "functools", "gc", "getpass", "glob", "gzip",
    "hashlib", "heapq", "hmac", "html", "http", "importlib", "inspect", "io", "itertools", "json",
    "linecache", "locale", "logging", "math", "mimetypes", "multiprocessing", "numbers", "operator",
    "os", "pathlib", "pickle", "platform", "pprint", "queue", "random", "re", "reprlib", "sched",
    "secrets", "shutil", "signal", "socket", "sqlite3", "stat", "string", "struct", "subprocess",
    "sys", "tarfile", "tempfile", "textwrap", "threading", "time", "tkinter", "traceback", "types",
    "typing", "unicodedata", "urllib", "uuid", "warnings", "weakref", "webbrowser", "xml", "zipfile",
    "zlib", "winreg", "msvcrt", "unittest", "doctest", "pdb", "timeit", "cProfile", "tracemalloc",
  ]);

  const els = {};
  const $id = (id) => {
    if (!els[id]) els[id] = document.getElementById(id);
    return els[id];
  };
  const $all = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const state = {
    apiBase: "",
    health: null,
    serviceState: "checking",
    limits: { ...DEFAULT_LIMITS },
    segments: { console: true, onefile: true, optimize: 0 },
    iconFile: null,
    iconUrl: null,
    dataFiles: [],
    uploadedInfo: null,
    inlineError: null,
    prefsReady: false,
    modalLastFocus: null,
    modalTest: null,
    job: {
      id: null,
      active: false,
      terminal: false,
      status: "idle",
      progress: 0,
      stage: "queued",
      logs: [],
      logSeqs: new Set(),
      result: null,
      error: null,
      startedAt: 0,
      watchdogFails: 0,
      es: null,
      elapsedTimer: null,
      watchdog: null,
    },
  };

  // -------------------------------------------------------------------- helpers
  function normalizeBase(raw) {
    return String(raw == null ? "" : raw).trim().replace(/\/+$/, "");
  }

  function apiUrl(path) {
    return `${state.apiBase}${path}`;
  }

  function motionReduced() {
    return window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  function scrollToEl(node, block = "start") {
    if (!node) return;
    node.scrollIntoView({ behavior: motionReduced() ? "auto" : "smooth", block });
  }

  function formatBytes(bytes) {
    const value = Number(bytes) || 0;
    if (value >= 1073741824) return `${(value / 1073741824).toFixed(1).replace(/\.0$/, "")} GB`;
    if (value >= 1048576) return `${(value / 1048576).toFixed(value % 1048576 === 0 ? 0 : 1)} MB`;
    if (value >= 1024) return `${(value / 1024).toFixed(value % 1024 === 0 ? 0 : 1)} KB`;
    return `${value} B`;
  }

  function formatTtl(seconds) {
    const value = Number(seconds) || 3600;
    if (value >= 3600 && value % 3600 === 0) return `${value / 3600} 小时`;
    if (value >= 60) return `${Math.round(value / 60)} 分钟`;
    return `${value} 秒`;
  }

  function formatClock(totalSeconds) {
    const seconds = Math.max(0, Math.floor(totalSeconds));
    const minutes = Math.floor(seconds / 60);
    return `${String(minutes).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
  }

  class ApiError extends Error {
    constructor(error, status = 0) {
      const normalized = error && typeof error === "object"
        ? error
        : { code: "UNKNOWN", message: String(error || "请求失败"), hint: "" };
      super(normalized.message || "请求失败");
      this.name = "ApiError";
      this.error = normalized;
      this.status = status;
    }
  }

  function errorFromResponse(res, data) {
    if (data && data.error && typeof data.error === "object") {
      return new ApiError(data.error, res.status);
    }
    return new ApiError({
      code: `HTTP_${res.status}`,
      message: res.status === 413 ? "提交内容过大" : `请求失败（HTTP ${res.status}）`,
      hint: "请稍后重试，或检查服务端状态。",
    }, res.status);
  }

  async function fetchWithTimeout(url, options = {}, timeout = 15000) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeout);
    try {
      return await fetch(url, { ...options, signal: controller.signal });
    } finally {
      clearTimeout(timer);
    }
  }

  function iconUse(name) {
    return `<svg class="icon"><use href="#i-${name}"></use></svg>`;
  }

  // --------------------------------------------------------------------- toasts
  function showToast(message, type = "info", timeout = 3600) {
    const stack = $id("toastStack");
    const node = document.createElement("div");
    node.className = `toast${type === "success" ? " is-success" : type === "error" ? " is-error" : ""}`;
    node.setAttribute("role", type === "error" ? "alert" : "status");
    node.innerHTML = iconUse(type === "success" ? "check" : type === "error" ? "alert" : "info");
    const span = document.createElement("span");
    span.textContent = message;
    node.appendChild(span);
    stack.appendChild(node);
    setTimeout(() => {
      node.classList.add("is-leaving");
      setTimeout(() => node.remove(), 240);
    }, timeout);
  }

  // ------------------------------------------------------------- api base / health
  function isStaticHosting() {
    return location.protocol === "file:" || location.hostname.endsWith(".github.io") || location.hostname === "github.io";
  }

  function resolveInitialApiBase() {
    let saved = null;
    try {
      saved = localStorage.getItem(STORAGE.apiBase);
    } catch (_err) {
      saved = null;
    }
    if (saved !== null) return normalizeBase(saved);
    const cfg = normalizeBase(window.PY2EXE_CONFIG && window.PY2EXE_CONFIG.apiBase);
    if (cfg) return cfg;
    if (location.protocol === "file:") return "http://127.0.0.1:8000";
    return "";
  }

  function setServiceState(next) {
    state.serviceState = next;
    const pill = $id("apiStatusBtn");
    pill.classList.remove("is-checking", "is-online", "is-warning", "is-offline", "is-unconfigured");
    pill.classList.add(`is-${next}`);
    const labels = {
      checking: "检测服务…",
      online: "服务在线",
      warning: "节点受限",
      offline: "服务未连接",
      unconfigured: "未配置服务",
    };
    $id("apiStatusText").textContent = labels[next] || "服务状态";
    updateBuildButton();
  }

  function updateBuildButton() {
    const btn = $id("buildBtn");
    const label = $id("buildBtnText");
    if (!btn || !label) return;
    if (state.job.active) {
      btn.disabled = true;
      label.textContent = "正在转换…";
      return;
    }
    const labels = {
      checking: "检测服务中…",
      online: "开始转换",
      warning: "当前节点不可用",
      offline: "服务未连接",
      unconfigured: "请先配置服务",
    };
    btn.disabled = state.serviceState !== "online";
    label.textContent = labels[state.serviceState] || "开始转换";
  }

  function updateLimits(limits) {
    state.limits = { ...DEFAULT_LIMITS, ...(limits || {}) };
    const lim = state.limits;
    $id("limitCode").textContent = formatBytes(lim.max_code_bytes);
    $id("limitData").textContent = `最多 ${lim.max_data_files} 个 / 共 ${formatBytes(lim.max_data_total_bytes)}`;
    $id("limitIcon").textContent = `≤ ${formatBytes(lim.max_icon_bytes)}`;
    $id("limitTimeout").textContent = `${lim.build_timeout_seconds} 秒`;
    $id("limitTtl").textContent = formatTtl(lim.job_ttl_seconds);
    $id("limitConcurrency").textContent = `每 IP 最多 ${lim.max_active_jobs_per_ip} 个`;
    $id("uploadLimitText").textContent = formatBytes(lim.max_code_bytes);
    if (!state.iconFile) {
      $id("iconHint").textContent = `建议包含 16 / 32 / 48 / 256 像素，不超过 ${formatBytes(lim.max_icon_bytes)}`;
    }
  }

  function updateBanner() {
    const banner = $id("serviceBanner");
    const title = $id("bannerTitle");
    const text = $id("bannerText");
    const retry = $id("bannerRetryBtn");
    const settingsBtn = $id("bannerSettingsBtn");
    banner.classList.remove("is-error", "is-info", "hidden");
    retry.classList.remove("hidden");
    const status = state.serviceState;

    if (status === "online") {
      banner.classList.add("hidden");
      return;
    }
    if (status === "checking") {
      banner.classList.add("hidden");
      return;
    }
    if (status === "unconfigured") {
      banner.classList.add("is-info");
      title.textContent = "还没有连接转换服务";
      text.textContent = "当前页面是静态前端（GitHub Pages 无法运行 PyInstaller）。请先将后端部署到一台 Windows 主机，再点击右侧按钮填写服务地址。";
      retry.classList.add("hidden");
      settingsBtn.textContent = "配置服务地址";
      return;
    }
    if (status === "offline") {
      banner.classList.add("is-error");
      title.textContent = "无法连接转换服务";
      text.textContent = state.apiBase
        ? `请求 ${state.apiBase}/api/health 失败。请确认后端已启动、地址正确；如果当前页面是 HTTPS，后端也必须使用 HTTPS。`
        : "同源后端未响应。请启动后端服务，或点击右侧按钮配置独立的 Windows 构建节点地址。";
      settingsBtn.textContent = "配置服务地址";
      return;
    }
    if (status === "warning" && state.health) {
      const h = state.health;
      if (!h.pyinstaller_ready) {
        title.textContent = "构建节点未安装 PyInstaller";
        text.textContent = `已连接 ${h.platform_label || h.platform} 节点，但后端缺少 PyInstaller。请在构建节点执行 pip install -r backend/requirements.txt 后重启服务。`;
      } else {
        title.textContent = `已连接 ${h.platform_label || h.platform} 构建节点，无法生成 Windows .exe`;
        text.textContent = "PyInstaller 只能生成当前系统的可执行文件。请将后端部署到 Windows 主机后再试；当前节点仍可用于测试或生成对应系统的程序。";
      }
      banner.classList.add("is-info");
      settingsBtn.textContent = "检查服务地址";
    }
  }

  function updateApiDocsLink() {
    const link = $id("apiDocsLink");
    if (state.health) {
      const base = state.apiBase || (location.protocol === "file:" ? "http://127.0.0.1:8000" : location.origin);
      link.href = `${base}/docs`;
      link.classList.remove("hidden");
    } else {
      link.href = "#";
      link.classList.add("hidden");
    }
  }

  async function refreshHealth(options = {}) {
    if (!options.silent) setServiceState("checking");
    if (!state.apiBase && isStaticHosting()) {
      state.health = null;
      setServiceState("unconfigured");
      updateBanner();
      updateApiDocsLink();
      return;
    }
    let url;
    if (state.apiBase) url = `${state.apiBase}/api/health`;
    else if (location.protocol === "file:") url = "http://127.0.0.1:8000/api/health";
    else url = `${location.origin}/api/health`;
    try {
      const res = await fetchWithTimeout(url, { headers: { Accept: "application/json" } }, 7000);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      if (!data || data.status !== "ok" || !data.platform) throw new Error("invalid response");
      state.health = data;
      updateLimits(data.limits);
      if (!data.pyinstaller_ready || data.platform !== "windows") setServiceState("warning");
      else setServiceState("online");
    } catch (_err) {
      state.health = null;
      setServiceState("offline");
    }
    updateBanner();
    updateApiDocsLink();
  }

  // ---------------------------------------------------------------- settings modal
  function setModalStatus(text, cls = "") {
    const box = $id("modalStatus");
    box.className = `modal-status${cls ? ` ${cls}` : ""}`;
    $id("modalStatusText").textContent = text;
  }

  function describeHealth(data) {
    const pyi = data.pyinstaller_version ? `PyInstaller ${data.pyinstaller_version}` : "PyInstaller 未安装";
    let text = `连接成功 · ${data.platform_label || data.platform} · Python ${data.python_version || "?"} · ${pyi}`;
    if (!data.pyinstaller_ready) text += "。节点尚未安装 PyInstaller，无法开始构建。";
    else if (data.platform !== "windows") text += "。注意：非 Windows 节点生成的不是 .exe。";
    return text;
  }

  function validateBaseInput(raw) {
    const value = normalizeBase(raw);
    if (value) {
      if (!/^https?:\/\/[^\s/]+/i.test(value)) {
        throw new ApiError({
          code: "INVALID_URL",
          message: "服务地址格式无效",
          hint: "请输入以 http:// 或 https:// 开头的完整地址，例如 https://py2exe.example.com。",
        });
      }
      try {
        new URL(value);
      } catch (_err) {
        throw new ApiError({
          code: "INVALID_URL",
          message: "服务地址格式无效",
          hint: "请输入以 http:// 或 https:// 开头的完整地址。",
        });
      }
    }
    if (!value && isStaticHosting()) {
      throw new ApiError({
        code: "EMPTY_API_BASE",
        message: "请填写构建节点的完整地址",
        hint: "当前页面由静态托管提供，留空无法连接后端。例如 https://py2exe.example.com。",
      });
    }
    if (location.protocol === "https:" && value.startsWith("http://") && !/^http:\/\/(localhost|127\.0\.0\.1)(:|\/|$)/i.test(value)) {
      throw new ApiError({
        code: "MIXED_CONTENT",
        message: "HTTPS 页面无法请求 HTTP 服务",
        hint: "请为后端配置 HTTPS 证书，或使用 localhost / 127.0.0.1 本机地址调试。",
      });
    }
    return value;
  }

  async function fetchHealthForBase(raw) {
    const base = validateBaseInput(raw);
    let url;
    if (base) url = `${base}/api/health`;
    else if (location.protocol === "file:") url = "http://127.0.0.1:8000/api/health";
    else url = `${location.origin}/api/health`;
    let res;
    try {
      res = await fetchWithTimeout(url, { headers: { Accept: "application/json" } }, 7000);
    } catch (_err) {
      throw new ApiError({
        code: "NETWORK_ERROR",
        message: "无法连接该地址",
        hint: "请确认后端已启动、地址与端口正确，并检查网络与防火墙设置。",
      });
    }
    if (!res.ok) {
      throw new ApiError({
        code: `HTTP_${res.status}`,
        message: `服务返回 HTTP ${res.status}`,
        hint: "请确认地址指向 Py2EXE Online 后端（健康检查接口为 /api/health）。",
      });
    }
    let data;
    try {
      data = await res.json();
    } catch (_err) {
      throw new ApiError({
        code: "INVALID_RESPONSE",
        message: "服务返回了无法解析的内容",
        hint: "请确认该地址是 Py2EXE Online 后端，而不是普通网站。",
      });
    }
    if (!data || data.status !== "ok" || !data.platform) {
      throw new ApiError({
        code: "INVALID_RESPONSE",
        message: "该地址不是有效的 Py2EXE Online 转换服务",
        hint: "请检查服务地址是否正确。",
      });
    }
    return data;
  }

  async function runModalConnectionTest(raw) {
    setModalStatus("正在测试连接…", "");
    state.modalTest = null;
    try {
      const data = await fetchHealthForBase(raw);
      const cls = !data.pyinstaller_ready ? "is-error" : data.platform !== "windows" ? "is-warn" : "is-ok";
      state.modalTest = { base: normalizeBase(raw), data };
      setModalStatus(describeHealth(data), cls);
      return data;
    } catch (err) {
      const hint = err && err.error && err.error.hint ? ` ${err.error.hint}` : "";
      setModalStatus(`连接失败：${err.message || "未知错误"}。${hint}`, "is-error");
      throw err;
    }
  }

  function openSettings() {
    state.modalLastFocus = document.activeElement;
    $id("apiBaseInput").value = state.apiBase;
    if (state.health) {
      setModalStatus(describeHealth(state.health), !state.health.pyinstaller_ready ? "is-error" : state.health.platform !== "windows" ? "is-warn" : "is-ok");
    } else if (state.serviceState === "unconfigured") {
      setModalStatus("尚未配置转换服务。请填写 Windows 构建节点的 HTTPS 地址后点击“测试连接”。", "");
    } else if (state.serviceState === "offline") {
      setModalStatus("当前服务地址无法连接，请检查地址或重新测试。", "is-error");
    } else {
      setModalStatus("尚未检测，可点击“测试连接”。", "");
    }
    $id("settingsModal").classList.remove("hidden");
    document.body.classList.add("modal-open");
    setTimeout(() => $id("apiBaseInput").focus(), 40);
  }

  function closeSettings() {
    $id("settingsModal").classList.add("hidden");
    document.body.classList.remove("modal-open");
    if (state.modalLastFocus && typeof state.modalLastFocus.focus === "function") {
      try { state.modalLastFocus.focus(); } catch (_err) { /* ignore */ }
    }
  }

  async function saveSettings() {
    let base;
    try {
      base = validateBaseInput($id("apiBaseInput").value);
    } catch (err) {
      setModalStatus(`${err.message}。${(err.error && err.error.hint) || ""}`, "is-error");
      return;
    }
    state.apiBase = base;
    try {
      localStorage.setItem(STORAGE.apiBase, base);
    } catch (_err) { /* ignore */ }
    closeSettings();
    showToast("服务地址已保存，正在重新检测…", "info");
    await refreshHealth();
  }

  async function resetSettings() {
    try { localStorage.removeItem(STORAGE.apiBase); } catch (_err) { /* ignore */ }
    state.apiBase = resolveInitialApiBase();
    $id("apiBaseInput").value = state.apiBase;
    try {
      await runModalConnectionTest(state.apiBase);
    } catch (_err) { /* status already shown */ }
    await refreshHealth({ silent: true });
  }

  // -------------------------------------------------------------------- tabs
  function switchTab(name) {
    const isPaste = name === "paste";
    $id("tabPaste").classList.toggle("is-active", isPaste);
    $id("tabPaste").setAttribute("aria-selected", String(isPaste));
    $id("tabUpload").classList.toggle("is-active", !isPaste);
    $id("tabUpload").setAttribute("aria-selected", String(!isPaste));
    $id("panePaste").classList.toggle("hidden", !isPaste);
    $id("paneUpload").classList.toggle("hidden", isPaste);
  }

  // ------------------------------------------------------------------- editor
  function updateLineNumbers() {
    const value = $id("codeInput").value;
    const count = value.split("\n").length;
    let text = "";
    for (let i = 1; i <= count; i += 1) text += `${i}\n`;
    const gutter = $id("lineNumbers");
    gutter.textContent = text;
    gutter.scrollTop = $id("codeInput").scrollTop;
  }

  function updateEditorStats() {
    const value = $id("codeInput").value;
    $id("statLines").textContent = `${value ? value.split("\n").length : 0} 行`;
    $id("statChars").textContent = `${value.length} 字符`;
  }

  function syncEditorView() {
    updateLineNumbers();
    updateEditorStats();
  }

  function setCode(code, name) {
    const textarea = $id("codeInput");
    textarea.value = code;
    if (name) $id("sourceName").value = name;
    try { textarea.setSelectionRange(0, 0); } catch (_err) { /* ignore */ }
    syncEditorView();
    hideInlineError();
    updateDepPreview();
    textarea.scrollTop = 0;
    $id("lineNumbers").scrollTop = 0;
  }

  function normalizeSourceName() {
    let raw = $id("sourceName").value.trim();
    raw = raw.replace(/^.*[\\/]/, "");
    raw = raw.replace(/[<>:"/\\|?*\x00-\x1f]/g, "_").replace(/\s+/g, "_").replace(/^[._]+|[._]+$/g, "");
    if (!raw) raw = "main";
    if (/^pyw?$/i.test(raw) && raw.length <= 3) raw = "main";
    if (!/\.pyw?$/i.test(raw)) raw += ".py";
    if (raw.length > 64) {
      const ext = raw.toLowerCase().endsWith(".pyw") ? ".pyw" : ".py";
      raw = `${raw.slice(0, 64 - ext.length).replace(/[._]+$/g, "")}${ext}`;
    }
    $id("sourceName").value = raw;
    return raw;
  }

  function showInlineError(error) {
    if (!error || (error.code !== "SYNTAX_ERROR" && !error.line)) {
      hideInlineError();
      return;
    }
    state.inlineError = error;
    $id("inlineErrorTitle").textContent = "代码语法错误";
    $id("inlineErrorMsg").textContent = error.message || "代码存在语法错误";
    const snippet = $id("inlineErrorSnippet");
    if (error.source_line != null && error.source_line !== "") {
      const lineNo = String(error.line || 1).padStart(3, " ");
      const col = Math.max(1, Number(error.column) || 1);
      snippet.textContent = `${lineNo} | ${error.source_line}\n    | ${" ".repeat(col - 1)}^`;
      snippet.classList.remove("hidden");
    } else {
      snippet.textContent = "";
      snippet.classList.add("hidden");
    }
    $id("inlineError").classList.remove("hidden");
  }

  function hideInlineError() {
    state.inlineError = null;
    $id("inlineError").classList.add("hidden");
  }

  function locateErrorLine() {
    const error = state.inlineError;
    if (!error) return;
    switchTab("paste");
    const textarea = $id("codeInput");
    const lines = textarea.value.split("\n");
    const line = Math.max(1, Math.min(Number(error.line) || 1, lines.length));
    let start = 0;
    for (let i = 0; i < line - 1; i += 1) start += lines[i].length + 1;
    const end = start + lines[line - 1].length;
    scrollToEl($id("editorShell"), "center");
    setTimeout(() => {
      textarea.focus();
      textarea.setSelectionRange(start, end);
      const lineHeight = parseFloat(getComputedStyle(textarea).lineHeight) || 22;
      textarea.scrollTop = Math.max(0, (line - 1) * lineHeight - textarea.clientHeight / 3);
      $id("lineNumbers").scrollTop = textarea.scrollTop;
    }, 80);
  }

  // -------------------------------------------------------- dependency preview
  let depPreviewTimer = null;

  function scheduleDepPreview() {
    clearTimeout(depPreviewTimer);
    depPreviewTimer = setTimeout(updateDepPreview, 160);
  }

  function lookupPreviewModule(name) {
    const parts = name.split(".").filter(Boolean);
    for (let i = parts.length; i > 0; i -= 1) {
      const key = parts.slice(0, i).join(".");
      if (PREVIEW_MAP[key]) return { key, pkg: PREVIEW_MAP[key] };
    }
    return null;
  }

  function updateDepPreview() {
    const container = $id("depChips");
    if (!container) return;
    const code = $id("codeInput").value;
    container.textContent = "";
    if (!code.trim()) {
      const empty = document.createElement("span");
      empty.className = "dep-empty";
      empty.textContent = "输入代码后自动识别第三方库";
      container.appendChild(empty);
      return;
    }
    const sourceStem = ($id("sourceName").value || "main.py").replace(/\.pyw?$/i, "") || "main";
    const localNames = new Set([sourceStem, "main", "__main__"]);
    const found = [];
    const stdFound = [];
    const seenPkgs = new Set();
    const addRoot = (rawName) => {
      const name = String(rawName || "").trim();
      if (!name) return;
      const root = name.split(".")[0];
      if (!root || localNames.has(root) || root.startsWith("_")) return;
      if (STDLIB_PREVIEW.has(root)) {
        if (root === "tkinter" && !stdFound.includes("tkinter")) stdFound.push("tkinter");
        return;
      }
      const hit = lookupPreviewModule(name);
      if (hit) {
        if (!seenPkgs.has(hit.pkg)) {
          seenPkgs.add(hit.pkg);
          found.push({ pkg: hit.pkg, key: hit.key });
        }
      }
    };

    const importRe = /^[ \t]*(?:from[ \t]+([A-Za-z_][\w.]*)[ \t]+import|import[ \t]+([^\n#]+))/gm;
    let match;
    while ((match = importRe.exec(code)) !== null) {
      if (match[1]) {
        addRoot(match[1]);
      } else if (match[2]) {
        match[2].split(",").forEach((part) => {
          const cleaned = part.replace(/\s+as\s+.*$/i, "").trim();
          if (cleaned) addRoot(cleaned);
        });
      }
    }
    const dynamicRe = /(?:import_module|__import__)\(\s*['"]([A-Za-z_][\w.]*)['"]/g;
    while ((match = dynamicRe.exec(code)) !== null) addRoot(match[1]);

    if (!found.length && !stdFound.length) {
      const empty = document.createElement("span");
      empty.className = "dep-empty";
      empty.textContent = "未检测到第三方依赖（仅使用标准库或本地模块）";
      container.appendChild(empty);
      return;
    }
    found.slice(0, 14).forEach((item) => {
      const chip = document.createElement("span");
      chip.className = `dep-chip${PREVIEW_HEAVY.has(item.pkg) ? " is-heavy" : ""}`;
      chip.textContent = item.pkg;
      if (PREVIEW_COLLECT_ALL.has(item.pkg)) {
        const em = document.createElement("em");
        em.textContent = "自动收集";
        chip.appendChild(em);
      } else if (PREVIEW_HEAVY.has(item.pkg)) {
        const em = document.createElement("em");
        em.textContent = "体积较大";
        chip.appendChild(em);
      }
      container.appendChild(chip);
    });
    if (found.length > 14) {
      const more = document.createElement("span");
      more.className = "dep-chip is-stdlib";
      more.textContent = `+${found.length - 14}`;
      container.appendChild(more);
    }
    stdFound.forEach((name) => {
      const chip = document.createElement("span");
      chip.className = "dep-chip is-stdlib";
      chip.textContent = name;
      const em = document.createElement("em");
      em.textContent = "标准库";
      chip.appendChild(em);
      container.appendChild(chip);
    });
  }

  // -------------------------------------------------------------- file reading
  async function readPythonFile(file) {
    if (!file) return null;
    if (!/\.(py|pyw)$/i.test(file.name)) {
      throw new ApiError({
        code: "UNSUPPORTED_FILE",
        message: "仅支持 .py 或 .pyw 格式的 Python 源文件",
        hint: "请检查文件扩展名，或直接把代码粘贴到编辑器中。",
      });
    }
    if (file.size > state.limits.max_code_bytes) {
      throw new ApiError({
        code: "CODE_TOO_LARGE",
        message: `文件超过大小上限（${formatBytes(state.limits.max_code_bytes)}）`,
        hint: "请精简代码或拆分项目后分次转换。",
      });
    }
    if (file.size === 0) {
      throw new ApiError({ code: "INVALID_INPUT", message: "文件内容为空", hint: "请选择包含 Python 代码的文件。" });
    }
    const buffer = await file.arrayBuffer();
    const bytes = new Uint8Array(buffer);
    if (bytes.includes(0)) {
      throw new ApiError({ code: "INVALID_INPUT", message: "文件不是文本格式的 Python 源码", hint: "请确认上传的是 .py 文件。" });
    }
    let text = null;
    try {
      text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    } catch (_err) {
      for (const encoding of ["gb18030", "gbk"]) {
        try {
          text = new TextDecoder(encoding).decode(bytes);
          break;
        } catch (_err2) { /* try next */ }
      }
    }
    if (text == null) {
      throw new ApiError({ code: "INVALID_INPUT", message: "无法识别文件编码", hint: "请将文件另存为 UTF-8 编码后重新上传。" });
    }
    if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
    return text;
  }

  async function handleSourceFile(file, fromUploadTab = true) {
    if (!file) return;
    try {
      const text = await readPythonFile(file);
      if (text == null) return;
      setCode(text, file.name);
      state.uploadedInfo = { name: file.name, size: file.size };
      $id("uploadLoadedName").textContent = file.name;
      $id("uploadLoadedSize").textContent = `${formatBytes(file.size)} · 已载入编辑器，可继续编辑`;
      $id("uploadLoaded").classList.remove("hidden");
      switchTab("paste");
      showToast(`已载入 ${file.name}`, "success");
      if (fromUploadTab) $id("codeInput").focus({ preventScroll: true });
    } catch (err) {
      showToast(err.message || "读取文件失败", "error");
    }
  }

  // ------------------------------------------------------------------ options
  function setSegment(group, value) {
    const wrap = document.querySelector(`[data-segment="${group}"]`);
    if (!wrap) return;
    const target = group === "optimize" ? String(Number(value) || 0) : String(Boolean(value));
    $all(".seg-btn", wrap).forEach((btn) => {
      const active = btn.dataset.value === target;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-pressed", String(active));
    });
    if (group === "optimize") state.segments.optimize = Number(target) || 0;
    else state.segments[group] = target === "true";
  }

  function splitList(text) {
    // Commas inside extras brackets (e.g. pkg[a,b]) must not split the item.
    const result = [];
    let current = "";
    let depth = 0;
    for (const ch of String(text || "")) {
      if (ch === "[") depth += 1;
      else if (ch === "]") depth = Math.max(0, depth - 1);
      if (depth === 0 && (ch === "," || ch === "，" || ch === "\n" || ch === "\r")) {
        const item = current.trim();
        if (item) result.push(item);
        current = "";
      } else {
        current += ch;
      }
    }
    const last = current.trim();
    if (last) result.push(last);
    return result;
  }

  function collectOptions() {
    const fileVersion = $id("fileVersion").value.trim() || "1.0.0.0";
    const productVersion = $id("productVersion").value.trim() || fileVersion;
    return {
      exe_name: $id("exeName").value.trim(),
      console: state.segments.console,
      onefile: state.segments.onefile,
      clean: $id("cleanBuild").checked,
      uac_admin: $id("uacAdmin").checked,
      optimize: state.segments.optimize,
      auto_install: $id("autoInstall").checked,
      hidden_imports: splitList($id("hiddenImports").value),
      collect_all: splitList($id("collectAll").value),
      extra_packages: splitList($id("extraPackages").value),
      version_info: {
        file_version: fileVersion,
        product_version: productVersion,
        company: $id("companyName").value.trim(),
        product_name: $id("productName").value.trim(),
        file_description: $id("fileDescription").value.trim(),
        copyright: $id("copyrightText").value.trim(),
      },
    };
  }

  function validateOptionsLocal(options) {
    const versionRe = /^\d{1,4}(\.\d{1,4}){0,3}$/;
    for (const [label, value] of [["文件版本", options.version_info.file_version], ["产品版本", options.version_info.product_version]]) {
      if (!versionRe.test(value)) {
        throw new ApiError({
          code: "INVALID_OPTIONS",
          message: `${label}格式无效：${value}`,
          hint: "版本号应为 1.0.0 或 1.2.3.4 这样的 1-4 段数字，每段不超过 65535。",
        });
      }
      if (value.split(".").some((part) => Number(part) > 65535)) {
        throw new ApiError({
          code: "INVALID_OPTIONS",
          message: `${label}的每一段不能超过 65535`,
          hint: "请修改高级设置中的版本号。",
        });
      }
    }
    const moduleRe = /^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$/;
    for (const [label, list] of [["隐藏导入", options.hidden_imports], ["强制收集", options.collect_all]]) {
      for (const item of list) {
        if (!moduleRe.test(item)) {
          throw new ApiError({
            code: "INVALID_OPTIONS",
            message: `${label}模块名格式无效：${item}`,
            hint: "模块名应类似 requests、PIL 或 package.submodule，只能包含字母、数字、下划线和点。",
          });
        }
      }
    }
    for (const item of options.extra_packages) {
      if (item.startsWith("-") || item.includes("://") || /[;@\s]/.test(item) || item.length > 120) {
        throw new ApiError({
          code: "INVALID_OPTIONS",
          message: `额外依赖格式无效：${item}`,
          hint: "请填写 PyPI 包名，可带版本号，例如 requests==2.32.3；不支持 URL、本地路径或 pip 参数。",
        });
      }
    }
    if (options.hidden_imports.length > state.limits.max_hidden_imports) {
      throw new ApiError({ code: "INVALID_OPTIONS", message: `隐藏导入最多 ${state.limits.max_hidden_imports} 项` });
    }
    if (options.collect_all.length > state.limits.max_collect_all) {
      throw new ApiError({ code: "INVALID_OPTIONS", message: `强制收集模块最多 ${state.limits.max_collect_all} 项` });
    }
    if (options.extra_packages.length > state.limits.max_extra_packages) {
      throw new ApiError({ code: "INVALID_OPTIONS", message: `额外依赖最多 ${state.limits.max_extra_packages} 项` });
    }
  }

  let prefsTimer = null;

  function savePreferences() {
    if (!state.prefsReady) return;
    try {
      const payload = { v: 1, ...collectOptions() };
      localStorage.setItem(STORAGE.options, JSON.stringify(payload));
    } catch (_err) { /* storage may be unavailable */ }
  }

  function scheduleSavePreferences() {
    if (!state.prefsReady) return;
    clearTimeout(prefsTimer);
    prefsTimer = setTimeout(savePreferences, 180);
  }

  function restorePreferences() {
    let saved = null;
    try {
      const raw = localStorage.getItem(STORAGE.options);
      if (raw) saved = JSON.parse(raw);
    } catch (_err) {
      saved = null;
    }
    if (saved && saved.v === 1 && typeof saved === "object") {
      const setValue = (id, value) => {
        if (typeof value === "string" && $id(id)) $id(id).value = value;
      };
      setValue("exeName", saved.exe_name);
      setValue("hiddenImports", (saved.hidden_imports || []).join(", "));
      setValue("collectAll", (saved.collect_all || []).join(", "));
      setValue("extraPackages", (saved.extra_packages || []).join(", "));
      if (typeof saved.auto_install === "boolean") $id("autoInstall").checked = saved.auto_install;
      if (typeof saved.uac_admin === "boolean") $id("uacAdmin").checked = saved.uac_admin;
      if (typeof saved.clean === "boolean") $id("cleanBuild").checked = saved.clean;
      if (typeof saved.console === "boolean") setSegment("console", saved.console);
      if (typeof saved.onefile === "boolean") setSegment("onefile", saved.onefile);
      if ([0, 1, 2].includes(saved.optimize)) setSegment("optimize", saved.optimize);
      const vi = saved.version_info && typeof saved.version_info === "object" ? saved.version_info : {};
      if (typeof vi.file_version === "string") $id("fileVersion").value = vi.file_version;
      if (typeof vi.product_version === "string") $id("productVersion").value = vi.product_version;
      setValue("companyName", vi.company);
      setValue("productName", vi.product_name);
      setValue("fileDescription", vi.file_description);
      setValue("copyrightText", vi.copyright);
    }
    state.prefsReady = true;
  }

  function resetOptions(showToastFlag = true) {
    ["exeName", "productName", "companyName", "fileDescription", "copyrightText", "hiddenImports", "collectAll", "extraPackages"].forEach((id) => {
      $id(id).value = "";
    });
    $id("fileVersion").value = "1.0.0.0";
    $id("productVersion").value = "1.0.0.0";
    $id("autoInstall").checked = true;
    $id("uacAdmin").checked = false;
    $id("cleanBuild").checked = true;
    setSegment("console", true);
    setSegment("onefile", true);
    setSegment("optimize", 0);
    clearIcon(true);
    state.dataFiles = [];
    renderDataFiles();
    try { localStorage.removeItem(STORAGE.options); } catch (_err) { /* ignore */ }
    if (showToastFlag) showToast("已恢复默认构建配置", "success");
  }

  // ---------------------------------------------------------------------- icon
  function clearIcon(resetInput = true) {
    if (state.iconUrl) {
      try { URL.revokeObjectURL(state.iconUrl); } catch (_err) { /* ignore */ }
    }
    state.iconFile = null;
    state.iconUrl = null;
    const img = $id("iconPreview");
    img.classList.add("hidden");
    img.removeAttribute("src");
    const placeholder = $id("iconPreviewWrap").querySelector("svg");
    if (placeholder) placeholder.classList.remove("hidden");
    $id("iconName").textContent = "未选择图标";
    $id("iconHint").textContent = `建议包含 16 / 32 / 48 / 256 像素，不超过 ${formatBytes(state.limits.max_icon_bytes)}`;
    $id("iconRemoveBtn").classList.add("hidden");
    if (resetInput) $id("iconInput").value = "";
  }

  async function handleIconFile(file) {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".ico")) {
      showToast("图标必须是 .ico 格式文件", "error");
      return;
    }
    if (file.size > state.limits.max_icon_bytes) {
      showToast(`图标文件不能超过 ${formatBytes(state.limits.max_icon_bytes)}`, "error");
      return;
    }
    try {
      const head = new Uint8Array(await file.slice(0, 4).arrayBuffer());
      if (head.length < 4 || head[0] !== 0 || head[1] !== 0 || head[2] !== 1 || head[3] !== 0) {
        showToast("图标文件不是有效的 .ico 文件", "error");
        return;
      }
    } catch (_err) {
      showToast("无法读取图标文件", "error");
      return;
    }
    clearIcon(true);
    state.iconFile = file;
    state.iconUrl = URL.createObjectURL(file);
    const img = $id("iconPreview");
    img.src = state.iconUrl;
    img.classList.remove("hidden");
    const placeholder = $id("iconPreviewWrap").querySelector("svg");
    if (placeholder) placeholder.classList.add("hidden");
    $id("iconName").textContent = file.name;
    $id("iconHint").textContent = `${formatBytes(file.size)} · 已就绪，将写入 exe 图标资源`;
    $id("iconRemoveBtn").classList.remove("hidden");
  }

  // ---------------------------------------------------------------- data files
  function uniqueTarget(target) {
    const existing = new Set(state.dataFiles.map((item) => item.target));
    if (!existing.has(target)) return target;
    const dot = target.lastIndexOf(".");
    const stem = dot > 0 ? target.slice(0, dot) : target;
    const ext = dot > 0 ? target.slice(dot) : "";
    let index = 2;
    let candidate = `${stem}-${index}${ext}`;
    while (existing.has(candidate)) {
      index += 1;
      candidate = `${stem}-${index}${ext}`;
    }
    return candidate;
  }

  function renderDataFiles() {
    const list = $id("dataFileList");
    list.textContent = "";
    if (!state.dataFiles.length) {
      const empty = document.createElement("p");
      empty.className = "data-empty";
      empty.id = "dataEmpty";
      empty.textContent = "尚未添加附加数据文件";
      list.appendChild(empty);
      return;
    }
    state.dataFiles.forEach((item) => {
      const row = document.createElement("div");
      row.className = "data-item";
      const icon = document.createElement("span");
      icon.className = "data-item-icon";
      icon.innerHTML = iconUse("file");
      const meta = document.createElement("div");
      meta.className = "data-item-meta";
      const name = document.createElement("strong");
      name.textContent = item.file.name;
      name.title = item.file.name;
      const size = document.createElement("small");
      size.textContent = formatBytes(item.file.size);
      meta.append(name, size);
      const input = document.createElement("input");
      input.type = "text";
      input.className = "data-target-input";
      input.value = item.target;
      input.maxLength = 160;
      input.spellcheck = false;
      input.title = "打包后的相对路径，例如 config.json 或 assets/logo.png";
      input.setAttribute("aria-label", `目标路径：${item.file.name}`);
      input.addEventListener("input", () => { item.target = input.value.trim(); });
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "icon-btn small";
      remove.title = "移除文件";
      remove.setAttribute("aria-label", `移除 ${item.file.name}`);
      remove.innerHTML = iconUse("trash");
      remove.addEventListener("click", () => {
        state.dataFiles = state.dataFiles.filter((entry) => entry.id !== item.id);
        renderDataFiles();
      });
      row.append(icon, meta, input, remove);
      list.appendChild(row);
    });
  }

  function addDataFiles(fileList) {
    const lim = state.limits;
    let total = state.dataFiles.reduce((sum, item) => sum + item.file.size, 0);
    Array.from(fileList || []).forEach((file) => {
      if (state.dataFiles.length >= lim.max_data_files) {
        showToast(`附加数据文件最多 ${lim.max_data_files} 个`, "error");
        return;
      }
      if (file.size > lim.max_data_file_bytes) {
        showToast(`${file.name} 超过单文件上限 ${formatBytes(lim.max_data_file_bytes)}`, "error");
        return;
      }
      if (total + file.size > lim.max_data_total_bytes) {
        showToast(`附加数据总大小不能超过 ${formatBytes(lim.max_data_total_bytes)}`, "error");
        return;
      }
      const rawName = file.name.replace(/\\/g, "/").split("/").pop() || "data.bin";
      let target = rawName.replace(/[<>:"|?*\x00-\x1f]/g, "_").trim() || "data.bin";
      target = uniqueTarget(target);
      state.dataFiles.push({
        id: `f_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
        file,
        target,
      });
      total += file.size;
    });
    renderDataFiles();
  }

  // ------------------------------------------------------------------ job state
  function resetJobState() {
    closeStreams();
    Object.assign(state.job, {
      id: null,
      active: false,
      terminal: false,
      status: "idle",
      progress: 0,
      stage: "queued",
      logs: [],
      logSeqs: new Set(),
      result: null,
      error: null,
      startedAt: 0,
      watchdogFails: 0,
      es: null,
      elapsedTimer: null,
      watchdog: null,
    });
  }

  function closeStreams() {
    const job = state.job;
    if (job.es) {
      try { job.es.close(); } catch (_err) { /* ignore */ }
      job.es = null;
    }
    if (job.elapsedTimer) {
      clearInterval(job.elapsedTimer);
      job.elapsedTimer = null;
    }
    if (job.watchdog) {
      clearInterval(job.watchdog);
      job.watchdog = null;
    }
  }

  function updateElapsed() {
    const job = state.job;
    if (!job.startedAt) return;
    $id("elapsedTime").textContent = `已用时 ${formatClock((Date.now() - job.startedAt) / 1000)}`;
  }

  function updateStageSteps(stage) {
    const order = ["validate", "analyze", "install", "build", "collect"];
    let index = -1;
    if (stage === "done") index = order.length;
    else {
      const found = order.indexOf(stage);
      if (found >= 0) index = found;
    }
    $all("#stageSteps li").forEach((li, i) => {
      li.classList.toggle("is-done", index === order.length || i < index);
      li.classList.toggle("is-active", index >= 0 && index < order.length && i === index);
    });
  }

  function setProgressUI(progress, stage, message) {
    const job = state.job;
    const value = Math.max(0, Math.min(100, Number(progress) || 0));
    job.progress = Math.max(job.progress, value);
    if (stage) job.stage = stage;
    $id("progressPercent").textContent = `${Math.round(job.progress)}%`;
    $id("progressFill").style.width = `${job.progress}%`;
    $id("progressTrack").setAttribute("aria-valuenow", String(Math.round(job.progress)));
    if (message) $id("jobMessage").textContent = message;
    updateStageSteps(stage || job.stage);
    if (!job.terminal) {
      $id("jobTitle").textContent = job.stage === "queued" ? "排队中…" : "正在转换";
    }
  }

  function renderLogs() {
    const job = state.job;
    const output = $id("logOutput");
    output.textContent = job.logs.length ? job.logs.join("\n") : "等待日志输出…";
    $id("logCount").textContent = `${job.logs.length} 行`;
    output.scrollTop = output.scrollHeight;
  }

  function appendLog(line) {
    const job = state.job;
    if (!line) return;
    job.logs.push(line);
    if (job.logs.length > 400) job.logs.splice(0, job.logs.length - 400);
    renderLogs();
    $id("currentLogText").textContent = line.replace(/^\[(pip|pyinstaller)\]\s*/, "");
  }

  function beginJobUI() {
    closeStreams();
    const job = state.job;
    job.id = null;
    job.active = true;
    job.terminal = false;
    job.status = "queued";
    job.progress = 0;
    job.stage = "queued";
    job.logs = [];
    job.logSeqs = new Set();
    job.result = null;
    job.error = null;
    job.startedAt = Date.now();
    job.watchdogFails = 0;

    $id("jobPanel").classList.remove("hidden");
    $id("jobRunning").classList.remove("hidden");
    $id("jobSuccess").classList.add("hidden");
    $id("jobFailure").classList.add("hidden");
    $id("jobSpinner").classList.remove("hidden");
    $id("jobIconSuccess").classList.add("hidden");
    $id("jobIconError").classList.add("hidden");
    $id("jobTitle").textContent = "正在提交…";
    $id("jobIdLabel").textContent = "提交中";
    $id("elapsedTime").textContent = "已用时 00:00";
    $id("jobMessage").textContent = "正在提交代码与构建配置…";
    $id("progressPercent").textContent = "0%";
    $id("progressFill").style.width = "0%";
    $id("progressTrack").setAttribute("aria-valuenow", "0");
    updateStageSteps("queued");
    $id("currentLogText").textContent = "等待构建节点响应…";
    $id("logOutput").textContent = "等待日志输出…";
    $id("logCount").textContent = "0 行";
    $id("logDetails").open = false;

    job.elapsedTimer = setInterval(updateElapsed, 500);
    updateBuildButton();
    requestAnimationFrame(() => scrollToEl($id("jobPanel"), "start"));
  }

  function onProgressEvent(ev) {
    if (state.job.terminal) return;
    setProgressUI(ev.progress, ev.stage, ev.message || "");
  }

  function onLogEvent(ev) {
    const job = state.job;
    if (job.terminal) return;
    if (ev.seq != null) {
      if (job.logSeqs.has(ev.seq)) return;
      job.logSeqs.add(ev.seq);
    }
    appendLog(ev.message || "");
  }

  function onDoneEvent(ev) {
    if (state.job.terminal) return;
    if (ev.status === "succeeded" && ev.result) finishSuccess(ev.result);
    else finishFailure(ev.error || { code: "BUILD_FAILED", message: "构建失败", hint: "请查看构建日志了解详情。" });
  }

  function connectEvents(jobId) {
    const job = state.job;
    if (typeof EventSource === "undefined") {
      startWatchdog(jobId);
      return;
    }
    let es;
    try {
      es = new EventSource(`${apiUrl(`/api/jobs/${encodeURIComponent(jobId)}/events`)}?after=0`);
    } catch (_err) {
      startWatchdog(jobId);
      return;
    }
    job.es = es;
    es.addEventListener("progress", (event) => {
      try { onProgressEvent(JSON.parse(event.data)); } catch (_err) { /* ignore malformed event */ }
    });
    es.addEventListener("log", (event) => {
      try { onLogEvent(JSON.parse(event.data)); } catch (_err) { /* ignore malformed event */ }
    });
    es.addEventListener("done", (event) => {
      try {
        onDoneEvent(JSON.parse(event.data));
      } catch (_err) {
        syncSnapshot(jobId).catch(() => {});
      }
    });
    es.onerror = () => {
      if (state.job.terminal) {
        closeStreams();
        return;
      }
      // EventSource reconnects automatically with Last-Event-ID; the snapshot
      // check also finalizes the UI if the job already ended or disappeared.
      syncSnapshot(jobId).catch(() => {});
    };
    startWatchdog(jobId);
  }

  function startWatchdog(jobId) {
    const job = state.job;
    if (job.watchdog) clearInterval(job.watchdog);
    job.watchdog = setInterval(() => {
      if (state.job.terminal || state.job.id !== jobId) {
        if (state.job.watchdog) {
          clearInterval(state.job.watchdog);
          state.job.watchdog = null;
        }
        return;
      }
      syncSnapshot(jobId).catch(() => {});
    }, 2500);
  }

  function noteWatchdogFailure() {
    const job = state.job;
    if (job.terminal) return;
    job.watchdogFails += 1;
    if (job.watchdogFails >= 4) {
      finishFailure({
        code: "NETWORK_ERROR",
        message: "与转换服务的连接中断",
        hint: "请检查网络或构建节点状态；如果任务仍在运行，请稍后重新提交。",
      });
    }
  }

  async function syncSnapshot(jobId) {
    const job = state.job;
    if (job.terminal || job.id !== jobId) return;
    let res;
    try {
      res = await fetchWithTimeout(apiUrl(`/api/jobs/${encodeURIComponent(jobId)}`), { headers: { Accept: "application/json" } }, 6000);
    } catch (_err) {
      noteWatchdogFailure();
      return;
    }
    let data = null;
    try { data = await res.json(); } catch (_err) { data = null; }
    if (state.job.terminal || state.job.id !== jobId) return;
    if (!res.ok) {
      const error = errorFromResponse(res, data).error;
      if (res.status === 404) finishFailure(error);
      else noteWatchdogFailure();
      return;
    }
    job.watchdogFails = 0;
    if (data.status === "succeeded") {
      if (Array.isArray(data.logs) && data.logs.length) {
        job.logs = data.logs.slice();
        renderLogs();
      }
      finishSuccess(data.result);
      return;
    }
    if (data.status === "failed") {
      if (Array.isArray(data.logs) && data.logs.length) {
        job.logs = data.logs.slice();
        renderLogs();
      }
      finishFailure(data.error || { code: "BUILD_FAILED", message: "构建失败", hint: "请查看构建日志了解详情。" });
      return;
    }
    // Still queued or running. If the SSE stream is not open, mirror snapshot logs.
    if ((!job.es || job.es.readyState !== 1) && Array.isArray(data.logs)) {
      job.logs = data.logs.slice();
      renderLogs();
      if (data.logs.length) $id("currentLogText").textContent = data.logs[data.logs.length - 1].replace(/^\[(pip|pyinstaller)\]\s*/, "");
    }
    let message = data.message || "";
    if (data.status === "queued" && data.queue_position > 0) {
      message = `排队中，前面还有 ${data.queue_position} 个任务…`;
    }
    setProgressUI(data.progress, data.stage, message);
  }

  function friendlyFailureTitle(code) {
    const map = {
      SYNTAX_ERROR: "代码语法错误",
      INVALID_INPUT: "提交内容有误",
      INVALID_OPTIONS: "构建选项有误",
      INVALID_ICON: "图标文件无效",
      UNSUPPORTED_FILE: "文件类型不支持",
      CODE_TOO_LARGE: "代码超出大小限制",
      DATA_FILE_TOO_LARGE: "附加数据超出大小限制",
      ICON_TOO_LARGE: "图标超出大小限制",
      PAYLOAD_TOO_LARGE: "提交内容过大",
      DEPENDENCY_INSTALL_FAILED: "依赖安装失败",
      MISSING_DEPENDENCY: "缺少依赖模块",
      BUILD_TIMEOUT: "构建超时",
      ARTIFACT_TOO_LARGE: "生成文件过大",
      INVALID_URL: "服务地址无效",
      EMPTY_API_BASE: "尚未配置服务地址",
      MIXED_CONTENT: "服务地址协议不匹配",
      NETWORK_ERROR: "无法连接转换服务",
      RATE_LIMITED: "提交过于频繁",
      TOO_MANY_ACTIVE_JOBS: "已有任务正在进行",
      SERVER_BUSY: "构建节点繁忙",
      PYINSTALLER_UNAVAILABLE: "构建节点未就绪",
    };
    return map[code] || "转换失败";
  }

  function finishSuccess(result) {
    const job = state.job;
    if (!result) {
      finishFailure({ code: "BUILD_FAILED", message: "构建结果为空", hint: "请重试。" });
      return;
    }
    job.terminal = true;
    job.active = false;
    job.status = "succeeded";
    job.result = result;
    job.progress = 100;
    closeStreams();

    $id("jobRunning").classList.add("hidden");
    $id("jobFailure").classList.add("hidden");
    $id("jobSuccess").classList.remove("hidden");
    $id("jobTitle").textContent = "转换完成";
    $id("jobSpinner").classList.add("hidden");
    $id("jobIconError").classList.add("hidden");
    $id("jobIconSuccess").classList.remove("hidden");
    if (job.id) $id("jobIdLabel").textContent = `#${job.id.slice(0, 8)}`;

    const platformNames = { windows: "Windows", linux: "Linux", macos: "macOS" };
    const platformLabel = platformNames[result.platform] || result.platform || "未知平台";
    const isWindows = result.platform === "windows";
    const badge = $id("resultPlatform");
    badge.classList.toggle("is-warn", !isWindows);
    if (isWindows) badge.textContent = result.artifact_type === "zip" ? "Windows · ZIP" : "Windows x64";
    else badge.textContent = `${platformLabel}（非 Windows）`;

    if (!isWindows) {
      $id("successSubtitle").textContent = `当前构建节点为 ${platformLabel}，产物不是 Windows .exe`;
    } else if (result.artifact_type === "zip") {
      $id("successSubtitle").textContent = "文件夹压缩包已生成，解压后运行其中的程序";
    } else {
      $id("successSubtitle").textContent = "可执行文件已生成，可以下载了";
    }
    $id("resultFileName").textContent = result.filename;
    $id("resultFileSize").textContent = `${formatBytes(result.size)} · 构建耗时 ${Number(result.build_seconds || 0).toFixed(1)} 秒`;

    const sha = result.sha256 || "";
    $id("resultSha").textContent = sha ? `${sha.slice(0, 18)}…${sha.slice(-10)}` : "—";
    $id("resultSha").title = sha;

    // Warnings + notes.
    const warningsBox = $id("resultWarnings");
    warningsBox.textContent = "";
    const messages = [...(Array.isArray(result.warnings) ? result.warnings : []), ...(Array.isArray(result.notes) ? result.notes : [])];
    if (messages.length) {
      const title = document.createElement("strong");
      title.textContent = "构建提示";
      const list = document.createElement("ul");
      messages.forEach((message) => {
        const li = document.createElement("li");
        li.textContent = message;
        list.appendChild(li);
      });
      warningsBox.append(title, list);
      warningsBox.classList.remove("hidden");
    } else {
      warningsBox.classList.add("hidden");
    }

    // Dependencies summary.
    const depsBox = $id("resultDeps");
    depsBox.textContent = "";
    const deps = Array.isArray(result.dependencies) ? result.dependencies : [];
    if (deps.length) {
      const actionLabels = { installed: "已安装", install: "自动安装", missing: "缺失" };
      deps.forEach((dep) => {
        const chip = document.createElement("span");
        chip.className = `result-dep${dep.action === "missing" ? " is-missing" : ""}`;
        chip.textContent = dep.package;
        const em = document.createElement("em");
        em.textContent = actionLabels[dep.action] || dep.action || "";
        chip.appendChild(em);
        depsBox.appendChild(chip);
      });
      depsBox.classList.remove("hidden");
    } else {
      depsBox.classList.add("hidden");
    }

    const link = $id("downloadLink");
    const downloadPath = result.download_url || `/api/jobs/${job.id}/download`;
    link.href = apiUrl(downloadPath);
    link.setAttribute("download", result.filename);
    $id("downloadLabel").textContent = `下载 ${result.filename}`;

    const expires = Number(result.expires_at) || 0;
    if (expires > 0) {
      const remaining = Math.max(0, expires - Date.now() / 1000);
      const minutes = Math.round(remaining / 60);
      $id("expireNote").textContent = remaining >= 3600
        ? `下载链接将在约 ${Math.round(remaining / 3600)} 小时后失效`
        : `下载链接将在约 ${Math.max(1, minutes)} 分钟后失效`;
    } else {
      $id("expireNote").textContent = `下载链接将在 ${formatTtl(state.limits.job_ttl_seconds)} 后失效`;
    }

    updateBuildButton();
    showToast("转换完成，可以下载了", "success");
    requestAnimationFrame(() => scrollToEl($id("jobPanel"), "start"));
  }

  function finishFailure(error) {
    const job = state.job;
    const normalized = error && typeof error === "object" ? error : { code: "BUILD_FAILED", message: String(error || "构建失败"), hint: "" };
    const wasPreJob = !job.id;
    job.terminal = true;
    job.active = false;
    job.status = "failed";
    job.error = normalized;
    closeStreams();

    $id("jobPanel").classList.remove("hidden");
    $id("jobRunning").classList.add("hidden");
    $id("jobSuccess").classList.add("hidden");
    $id("jobFailure").classList.remove("hidden");
    $id("jobSpinner").classList.add("hidden");
    $id("jobIconSuccess").classList.add("hidden");
    $id("jobIconError").classList.remove("hidden");
    $id("jobTitle").textContent = wasPreJob ? "无法开始转换" : "转换失败";
    $id("jobIdLabel").textContent = wasPreJob ? "未提交" : `#${(job.id || "").slice(0, 8)}`;

    $id("failureTitle").textContent = friendlyFailureTitle(normalized.code);
    $id("failureMessage").textContent = normalized.message || "构建过程中出现问题";
    $id("failureHint").textContent = normalized.hint || "";

    const detailParts = [];
    if (normalized.detail) detailParts.push(String(normalized.detail));
    if (normalized.code) detailParts.push(`错误代码：${normalized.code}`);
    const detailBox = $id("failureDetail");
    if (detailParts.length) {
      $id("failureDetailText").textContent = detailParts.join("\n\n");
      detailBox.classList.remove("hidden");
      detailBox.open = false;
    } else {
      detailBox.classList.add("hidden");
    }

    const serviceCodes = new Set(["NETWORK_ERROR", "SERVER_BUSY", "RATE_LIMITED", "PYINSTALLER_UNAVAILABLE", "INTERNAL_ERROR", "HTTP_500", "HTTP_502", "HTTP_503"]);
    $id("failureSettingsBtn").classList.toggle("hidden", !serviceCodes.has(normalized.code));

    if (normalized.code === "SYNTAX_ERROR" || normalized.line) {
      showInlineError(normalized);
    } else {
      hideInlineError();
    }

    const quietCodes = new Set(["SYNTAX_ERROR", "INVALID_OPTIONS", "INVALID_INPUT", "INVALID_ICON", "UNSUPPORTED_FILE", "CODE_TOO_LARGE", "INVALID_URL", "EMPTY_API_BASE", "MIXED_CONTENT"]);
    if (job.logs.length) {
      $id("logDetails").open = !quietCodes.has(normalized.code);
    }

    updateBuildButton();
    requestAnimationFrame(() => {
      if (wasPreJob && (normalized.code === "SYNTAX_ERROR" || normalized.line)) {
        scrollToEl($id("inlineError"), "center");
      } else {
        scrollToEl($id("jobPanel"), "start");
      }
    });
  }

  function handlePreJobError(err) {
    const error = err instanceof ApiError ? err.error : { code: "UNKNOWN", message: err && err.message ? err.message : "操作失败", hint: "" };
    resetJobState();
    state.job.terminal = true;
    state.job.status = "failed";
    state.job.error = error;
    finishFailure(error);
  }

  // -------------------------------------------------------------------- build
  async function startBuild() {
    const job = state.job;
    if (job.active) return;
    if (state.serviceState !== "online") {
      openSettings();
      return;
    }
    hideInlineError();
    const code = $id("codeInput").value;
    if (!code.trim()) {
      showToast("请先输入或上传 Python 代码", "error");
      switchTab("paste");
      $id("codeInput").focus();
      return;
    }
    const sourceName = normalizeSourceName();
    let options;
    try {
      options = collectOptions();
      validateOptionsLocal(options);
    } catch (err) {
      handlePreJobError(err);
      return;
    }
    if (state.dataFiles.length) {
      const invalidTarget = state.dataFiles.find((item) => !item.target || item.target.trim() === "");
      if (invalidTarget) {
        handlePreJobError(new ApiError({
          code: "INVALID_OPTIONS",
          message: `请为 ${invalidTarget.file.name} 填写目标路径`,
          hint: "目标路径为相对路径，例如 config.json 或 assets/logo.png。",
        }));
        return;
      }
    }

    const form = new FormData();
    form.append("code", code);
    form.append("filename", sourceName);
    form.append("options", JSON.stringify(options));
    if (state.iconFile) form.append("icon", state.iconFile, state.iconFile.name);
    if (state.dataFiles.length) {
      state.dataFiles.forEach((item) => form.append("data_files", item.file, item.file.name));
      form.append("data_paths", JSON.stringify(state.dataFiles.map((item) => item.target)));
    }

    beginJobUI();
    let res;
    try {
      res = await fetchWithTimeout(apiUrl("/api/jobs"), { method: "POST", body: form }, 30000);
    } catch (_err) {
      finishFailure({
        code: "NETWORK_ERROR",
        message: "无法连接转换服务",
        hint: "请确认后端已启动、服务地址正确，并检查网络连接后重试。",
      });
      return;
    }
    let data = null;
    try { data = await res.json(); } catch (_err) { data = null; }
    if (!res.ok) {
      finishFailure(errorFromResponse(res, data).error);
      return;
    }
    if (!data || !data.job_id) {
      finishFailure({ code: "INVALID_RESPONSE", message: "服务返回了无效的任务信息", hint: "请确认后端版本与前端匹配后重试。" });
      return;
    }
    state.job.id = data.job_id;
    state.job.status = data.status || "queued";
    $id("jobIdLabel").textContent = `#${data.job_id.slice(0, 8)}`;
    connectEvents(data.job_id);
  }

  // --------------------------------------------------------------- event wiring
  function bindEvents() {
    // Tabs
    $all(".tab").forEach((tab) => {
      tab.addEventListener("click", () => switchTab(tab.dataset.tab));
    });

    // Editor
    const textarea = $id("codeInput");
    textarea.addEventListener("input", () => {
      syncEditorView();
      scheduleDepPreview();
      hideInlineError();
    });
    textarea.addEventListener("scroll", () => {
      $id("lineNumbers").scrollTop = textarea.scrollTop;
    });
    textarea.addEventListener("keydown", (event) => {
      if (event.key === "Tab" && !event.shiftKey && !event.ctrlKey && !event.metaKey && !event.altKey) {
        event.preventDefault();
        const start = textarea.selectionStart;
        const end = textarea.selectionEnd;
        let inserted = false;
        try {
          inserted = document.execCommand("insertText", false, "    ");
        } catch (_err) {
          inserted = false;
        }
        if (!inserted) {
          textarea.setRangeText("    ", start, end, "end");
          textarea.dispatchEvent(new Event("input", { bubbles: true }));
        }
      } else if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
        event.preventDefault();
        startBuild();
      }
    });
    $id("sourceName").addEventListener("blur", normalizeSourceName);
    $id("sourceName").addEventListener("change", normalizeSourceName);
    $id("sourceName").addEventListener("input", scheduleDepPreview);

    $id("sampleBtn").addEventListener("click", () => {
      setCode(SAMPLE_CODE, "hello_py2exe.py");
      state.uploadedInfo = null;
      $id("uploadLoaded").classList.add("hidden");
      switchTab("paste");
      $id("codeInput").focus();
      showToast("已载入示例代码", "success");
    });
    $id("clearBtn").addEventListener("click", () => {
      setCode("", "main.py");
      state.uploadedInfo = null;
      $id("uploadLoaded").classList.add("hidden");
      switchTab("paste");
      $id("codeInput").focus();
      showToast("已清空编辑器", "info");
    });

    // Inline error actions
    $id("inlineErrorClose").addEventListener("click", hideInlineError);
    $id("inlineErrorLocate").addEventListener("click", locateErrorLine);

    // Drag & drop into editor
    const shell = $id("editorShell");
    let dragDepth = 0;
    shell.addEventListener("dragenter", (event) => {
      if (!event.dataTransfer || !Array.from(event.dataTransfer.types || []).includes("Files")) return;
      event.preventDefault();
      dragDepth += 1;
      shell.classList.add("is-dragging");
    });
    shell.addEventListener("dragover", (event) => {
      event.preventDefault();
      if (event.dataTransfer) event.dataTransfer.dropEffect = "copy";
    });
    shell.addEventListener("dragleave", () => {
      dragDepth = Math.max(0, dragDepth - 1);
      if (dragDepth === 0) shell.classList.remove("is-dragging");
    });
    shell.addEventListener("drop", (event) => {
      event.preventDefault();
      dragDepth = 0;
      shell.classList.remove("is-dragging");
      const file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
      if (file) handleSourceFile(file, false);
    });

    // Upload tab
    const uploadZone = $id("uploadZone");
    const fileInput = $id("fileInput");
    uploadZone.addEventListener("click", () => fileInput.click());
    uploadZone.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        fileInput.click();
      }
    });
    uploadZone.addEventListener("dragover", (event) => {
      event.preventDefault();
      uploadZone.classList.add("is-dragging");
    });
    uploadZone.addEventListener("dragleave", () => uploadZone.classList.remove("is-dragging"));
    uploadZone.addEventListener("drop", (event) => {
      event.preventDefault();
      uploadZone.classList.remove("is-dragging");
      const file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
      if (file) handleSourceFile(file, true);
    });
    fileInput.addEventListener("change", () => {
      const file = fileInput.files && fileInput.files[0];
      fileInput.value = "";
      if (file) handleSourceFile(file, true);
    });
    $id("uploadEditBtn").addEventListener("click", () => {
      switchTab("paste");
      $id("codeInput").focus();
    });

    // Prevent the browser from navigating away when a file is dropped outside drop zones.
    ["dragover", "drop"].forEach((eventName) => {
      document.addEventListener(eventName, (event) => {
        if (event.dataTransfer && Array.from(event.dataTransfer.types || []).includes("Files")) {
          event.preventDefault();
        }
      });
    });

    // Segments
    $all(".segmented").forEach((wrap) => {
      const group = wrap.dataset.segment;
      $all(".seg-btn", wrap).forEach((btn) => {
        btn.addEventListener("click", () => {
          if (group === "optimize") setSegment(group, Number(btn.dataset.value));
          else setSegment(group, btn.dataset.value === "true");
          scheduleSavePreferences();
        });
      });
    });

    // Config inputs -> save preferences
    $id("exeName").addEventListener("input", (event) => {
      event.target.value = event.target.value.replace(/[<>:"/\\|?*\x00-\x1f]/g, "");
      scheduleSavePreferences();
    });
    ["autoInstall", "uacAdmin", "cleanBuild"].forEach((id) => {
      $id(id).addEventListener("change", scheduleSavePreferences);
    });
    ["fileVersion", "productVersion", "productName", "companyName", "fileDescription", "copyrightText", "hiddenImports", "collectAll", "extraPackages"].forEach((id) => {
      $id(id).addEventListener("input", scheduleSavePreferences);
    });
    $id("resetOptionsBtn").addEventListener("click", () => resetOptions(true));

    // Icon picker
    const iconInput = $id("iconInput");
    $id("iconPickBtn").addEventListener("click", () => iconInput.click());
    iconInput.addEventListener("change", () => {
      const file = iconInput.files && iconInput.files[0];
      iconInput.value = "";
      if (file) handleIconFile(file);
    });
    $id("iconRemoveBtn").addEventListener("click", () => {
      clearIcon(true);
      showToast("已移除图标", "info");
    });

    // Data files
    const dataInput = $id("dataFileInput");
    $id("addDataBtn").addEventListener("click", () => dataInput.click());
    dataInput.addEventListener("change", () => {
      addDataFiles(dataInput.files);
      dataInput.value = "";
    });

    // Build & job actions
    $id("buildBtn").addEventListener("click", startBuild);
    $id("newBuildBtn").addEventListener("click", () => {
      resetJobState();
      $id("jobPanel").classList.add("hidden");
      updateBuildButton();
      switchTab("paste");
      scrollToEl($id("editorShell"), "center");
      $id("codeInput").focus({ preventScroll: true });
    });
    $id("retryBtn").addEventListener("click", startBuild);
    $id("backToEditorBtn").addEventListener("click", () => {
      switchTab("paste");
      if (state.inlineError) {
        locateErrorLine();
      } else {
        scrollToEl($id("editorShell"), "center");
        $id("codeInput").focus({ preventScroll: true });
      }
    });
    $id("failureSettingsBtn").addEventListener("click", openSettings);
    $id("copyShaBtn").addEventListener("click", async () => {
      const sha = state.job.result && state.job.result.sha256;
      if (!sha) return;
      try {
        await navigator.clipboard.writeText(sha);
        showToast("已复制 SHA-256", "success");
      } catch (_err) {
        const helper = document.createElement("textarea");
        helper.value = sha;
        helper.style.position = "fixed";
        helper.style.opacity = "0";
        document.body.appendChild(helper);
        helper.select();
        try {
          document.execCommand("copy");
          showToast("已复制 SHA-256", "success");
        } catch (_err2) {
          showToast("复制失败，请手动选择文本复制", "error");
        }
        helper.remove();
      }
    });
    $id("toggleSuccessLogBtn").addEventListener("click", () => {
      const box = $id("logDetails");
      box.open = !box.open;
      if (box.open) scrollToEl(box, "nearest");
    });

    // Settings modal
    $id("settingsBtn").addEventListener("click", openSettings);
    $id("apiStatusBtn").addEventListener("click", openSettings);
    $id("settingsCloseBtn").addEventListener("click", closeSettings);
    $id("settingsModal").addEventListener("click", (event) => {
      if (event.target === $id("settingsModal")) closeSettings();
    });
    $id("apiTestBtn").addEventListener("click", () => {
      runModalConnectionTest($id("apiBaseInput").value).catch(() => {});
    });
    $id("apiSaveBtn").addEventListener("click", saveSettings);
    $id("apiResetBtn").addEventListener("click", resetSettings);
    $id("apiBaseInput").addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        saveSettings();
      }
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !$id("settingsModal").classList.contains("hidden")) closeSettings();
    });

    // Banner
    $id("bannerRetryBtn").addEventListener("click", () => refreshHealth());
    $id("bannerSettingsBtn").addEventListener("click", openSettings);

    // Clean up blob URLs when leaving the page.
    window.addEventListener("beforeunload", () => {
      if (state.iconUrl) {
        try { URL.revokeObjectURL(state.iconUrl); } catch (_err) { /* ignore */ }
      }
    });
  }

  // ----------------------------------------------------------------------- init
  function init() {
    state.apiBase = resolveInitialApiBase();
    bindEvents();
    restorePreferences();
    resetJobState();
    syncEditorView();
    updateDepPreview();
    updateLimits(DEFAULT_LIMITS);
    setServiceState("checking");
    updateBanner();
    updateApiDocsLink();
    updateBuildButton();
    refreshHealth();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
