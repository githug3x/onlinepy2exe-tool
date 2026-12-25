# Py2EXE Online

在线将 Python 代码转换为 Windows `.exe` 的全栈工具：**FastAPI + PyInstaller 构建后端** 与 **零依赖静态前端**。

用户可以在浏览器中粘贴代码或上传 `.py` 文件，自动分析第三方依赖，安装缺失的包，调用 PyInstaller 打包，并实时查看进度与日志，完成后一键下载可执行文件。用户本地无需安装 Python 或任何环境。

> **在线站点**：<https://githug3x.github.io/onlinepy2exe-tool/>
>
> 线上已接入永久免费的 Serverless 方案：**Cloudflare Pages Functions** 负责 API、限流、任务状态与 SSE，**GitHub Actions 的 Windows Runner** 负责真实 PyInstaller 打包，产物以短期 GitHub Release 资产保存并由 Cloudflare 代理下载。无需自备服务器；部署与维护说明见 [docs/CLOUDFLARE_FREE_DEPLOY.md](docs/CLOUDFLARE_FREE_DEPLOY.md)。本地 FastAPI 后端仍保留，可按 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) 自托管。

---

## 功能特性

- **两种输入方式**：代码编辑框直接粘贴 / 上传 `.py`、`.pyw` 文件 / 拖拽文件到编辑器或上传区；自动识别 UTF-8（含 BOM）与 GBK/GB18030 编码。
- **真实 PyInstaller 构建**：后端调用 PyInstaller 6.x 生成可直接运行的 Windows `.exe`；支持单文件模式与文件夹 ZIP 模式。
- **自动依赖检测与安装**：使用 `ast` 静态分析 `import`、`from ... import`、`importlib.import_module()`、`__import__()`，跳过标准库与本地模块，映射为 PyPI 包名；缺失依赖通过 `pip install --target` 安装到任务隔离目录。
- **常见库自动适配**：内置 100+ 常见库映射（Pillow、OpenCV、NumPy、Pandas、Matplotlib、scikit-learn、Requests、Flask、FastAPI、PyQt/PySide、customtkinter、ttkbootstrap、pygame、openpyxl、python-docx、PyMuPDF、cryptography、pywin32、pyserial、psutil、selenium、torch、tensorflow 等）；`customtkinter`、`ttkbootstrap` 自动追加 `--collect-all`。
- **实时进度与日志**：通过 SSE 推送校验、分析、依赖、打包、产物五个阶段，前端显示百分比、已用时、阶段步骤、当前日志与完整构建日志；断线自动重连并按 `Last-Event-ID` 续传，另有快照轮询兜底。
- **完整自定义**：输出名称、控制台/GUI、单文件/文件夹、`.ico` 图标、UAC 管理员权限、`--clean`、自动安装开关、版本信息（文件版本、产品版本、产品名称、公司、描述、版权）、隐藏导入、强制收集、额外依赖（支持版本号）、附加数据文件与目标路径、优化级别（0/1/2）。
- **友好错误提示**：语法错误精确到行列并给出中文修正建议与出错行片段；依赖安装失败、缺少模块、超时、图标无效、产物过大、限流、服务不可用等均有对应错误码、说明与处理建议。
- **稳定性与安全边界**：代码大小、数据文件数量/大小、图标大小、依赖数量、产物大小全部限制；每 IP 限流与并发限制；所有子进程使用参数数组调用（不经过 shell）、带超时并支持进程树终止；每个任务独立目录，完成后删除源码与中间文件，产物保留 1 小时后自动清理；静态分析阶段不执行用户代码。
- **响应式界面**：深色开发者工作台风格，桌面端双栏、移动端单栏；桌面、平板、手机均无横向溢出。
- **文档与测试**：单元测试 + API 测试 + 真实 PyInstaller 集成测试（构建并运行生成的 exe，验证依赖安装、图标、版本资源、附加数据文件、ZIP 模式）。

## 架构

```text
┌──────────────────────────┐        HTTPS / JSON + SSE        ┌──────────────────────────────────┐
│  静态前端 (GitHub Pages) │ ───────────────────────────────▶ │  Windows 构建节点                │
│  frontend/               │ ◀─────────────────────────────── │  FastAPI + PyInstaller           │
│  HTML / CSS / Vanilla JS │        /api/health               │  backend/                        │
└──────────────────────────┘        POST /api/jobs            │  ├─ AST 语法校验与依赖分析       │
                                    GET  /api/jobs/{id}/events │  ├─ pip install --target deps/   │
                                    GET  /api/jobs/{id}/download│  ├─ PyInstaller (onefile/onedir) │
                                                               │  └─ 产物校验、SHA-256、TTL 清理  │
                                                               └──────────────────────────────────┘
```

- 前端也可以由后端直接托管（`python backend/run.py` 后访问 `http://127.0.0.1:8000/`），此时同源调用，无需额外配置。
- 后端必须运行在 **Windows** 上才能生成 Windows `.exe`。PyInstaller 不支持跨平台交叉编译，Linux/macOS 节点只会生成对应系统的可执行文件；前端会检测并明确警告。

### 线上免费部署架构（当前采用）

```text
GitHub Pages (frontend/) ──HTTPS──▶ Cloudflare Pages Functions (API)
                                        ├─ 参数校验 / IP 限流 / 任务状态 (D1)
                                        ├─ 输入暂存 (KV)
                                        └─ GitHub Actions workflow_dispatch
                                                    │
                                      Windows Runner (windows-latest)
                                        ├─ backend/app: AST 校验、依赖安装、PyInstaller
                                        ├─ 构建结果上传 artifact
                                        └─ 发布临时 GitHub Release 资产
                                                    │
Cloudflare Pages Functions ◀──完成回调──────────────┘
        └─ /api/jobs/{id}/download 代理下载（30 分钟后自动清理）
```

- Cloudflare Workers/Pages Functions 本身是 Linux 边缘运行时，不能直接运行 PyInstaller；这里只把它们当作免费的控制面与下载代理。
- 真正的 Windows 打包在 GitHub Actions 免费 Windows Runner 上完成；公共仓库不消耗 Actions 分钟数。
- 详细资源、Secrets、限制与排障见 [docs/CLOUDFLARE_FREE_DEPLOY.md](docs/CLOUDFLARE_FREE_DEPLOY.md)。

## 目录结构

```text
online-py2exe/
├─ backend/
│  ├─ app/
│  │  ├─ main.py        # FastAPI 路由、CORS、错误处理、静态前端托管
│  │  ├─ config.py      # 环境变量与默认限制
│  │  ├─ models.py      # Pydantic 请求模型
│  │  ├─ analyzer.py    # 语法校验、import 提取、库映射与依赖分析
│  │  ├─ security.py    # 文件名、包名、路径、图标、版本号校验
│  │  ├─ builder.py     # pip + PyInstaller 构建流水线
│  │  └─ jobs.py        # 内存任务队列、SSE、限流、清理
│  ├─ tests/            # 单元 / API / 真实构建集成测试
│  ├─ requirements.txt
│  ├─ requirements-dev.txt
│  ├─ pytest.ini
│  ├─ run.py
│  └─ .env.example
├─ frontend/
│  ├─ index.html
│  ├─ config.js         # 前端 API 地址配置（当前指向 Cloudflare Pages API）
│  └─ assets/           # CSS / JS / SVG
├─ worker/              # Cloudflare Worker 控制面源码（Pages Functions 复用）
│  ├─ src/index.js      # API、D1/KV、限流、SSE、下载代理、清理
│  ├─ schema.sql        # D1 表结构
│  └─ wrangler.toml
├─ pages-api/           # Cloudflare Pages Functions 部署入口与配置
├─ actions/
│  ├─ requirements.txt  # Actions 构建最小依赖（仅 pyinstaller + pydantic）
│  ├─ build_job.py      # Windows Runner：拉取输入、运行 PyInstaller、回传进度
│  └─ publish_job.py    # 发布 GitHub Release 资产并通知 Worker 完成
├─ .github/workflows/
│  └─ build.yml         # workflow_dispatch 构建流水线（build + publish 两阶段）
├─ docs/
│  ├─ USER_GUIDE.md     # 使用说明（功能、选项、错误处理、API 示例）
│  ├─ DEPLOYMENT.md     # 自托管 Windows 构建节点部署
│  └─ CLOUDFLARE_FREE_DEPLOY.md  # Cloudflare Pages + GitHub Actions 免费部署
├─ deploy/
│  ├─ start-backend.ps1
│  ├─ Caddyfile.example
│  └─ workflows/        # 可选的 Actions 工作流模板（pages.yml / ci.yml）
├─ scripts/
│  └─ deploy-pages.ps1  # 把 frontend/ 发布到 gh-pages 分支
└─ README.md
```

## 快速开始（本机 Windows）

环境要求：Windows 10/11 x64、Python 3.10–3.13（开发与测试使用 3.13）、可访问 PyPI 的网络。前端为原生 HTML/CSS/JS，无需 Node.js 构建。

```powershell
cd online-py2exe
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements-dev.txt

cd backend
python run.py
```

打开 <http://127.0.0.1:8000/> 即可使用完整工作台；API 文档位于 <http://127.0.0.1:8000/docs>。

也可以使用脚本一键启动：

```powershell
powershell -ExecutionPolicy Bypass -File deploy\start-backend.ps1
```

### 运行测试

```powershell
cd backend

# 单元测试 + API 测试（快速，约 4 秒）
..\.venv\Scripts\python.exe -m pytest -m "not integration"

# 真实 PyInstaller 构建并运行生成的 exe（约 1 分钟）
..\.venv\Scripts\python.exe -m pytest -m integration
```

集成测试会真实构建两个可执行文件：

1. `hello-six.exe`：单文件 + 图标 + 版本信息 + `config.json` 附加数据 + 自动安装缺失依赖 `six`，下载后直接运行并校验输出。
2. `dir-demo-windows.zip`：文件夹模式，解压后运行内部 exe 并校验输出。

## 快速体验（不打开页面）

```powershell
# 1. 提交代码
curl.exe -X POST http://127.0.0.1:8000/api/jobs `
  -F "code=import sys; print('hello from exe', sys.argv[1:])" `
  -F "filename=hello.py" `
  -F 'options={"exe_name":"hello","console":true,"onefile":true}'

# 返回 {"job_id":"...","status":"queued",...}

# 2. 订阅进度（SSE）
curl.exe -N http://127.0.0.1:8000/api/jobs/<job_id>/events

# 3. 下载产物
curl.exe -o hello.exe http://127.0.0.1:8000/api/jobs/<job_id>/download
```

## 构建限制（默认值，均可通过环境变量调整）

| 项目 | 默认值 | 环境变量 |
| --- | --- | --- |
| 单文件代码大小 | 256 KB | `MAX_CODE_BYTES` |
| 附加数据文件 | 最多 8 个，单文件 2 MB，合计 6 MB | `MAX_DATA_FILES` / `MAX_DATA_FILE_BYTES` / `MAX_DATA_TOTAL_BYTES` |
| 图标文件 | 512 KB，仅 `.ico` | `MAX_ICON_BYTES` |
| 单次请求体 | 12 MB | `MAX_REQUEST_BYTES` |
| 第三方依赖数量 | 最多 20 个（自动处理） | `MAX_DEPENDENCIES` |
| 额外依赖 / 隐藏导入 / 强制收集 | 10 / 30 / 15 项 | `MAX_EXTRA_PACKAGES` / `MAX_HIDDEN_IMPORTS` / `MAX_COLLECT_ALL` |
| 依赖安装超时 | 240 秒 | `PIP_TIMEOUT_SECONDS` |
| PyInstaller 构建超时 | 420 秒 | `BUILD_TIMEOUT_SECONDS` |
| 产物大小上限 | 512 MB | `MAX_ARTIFACT_BYTES` |
| 产物保留时间 | 1 小时 | `JOB_TTL_SECONDS` |
| 并发构建 | 1（全局） | `MAX_CONCURRENT_BUILDS` |
| 每 IP 同时进行的任务 | 2 | `MAX_ACTIVE_JOBS_PER_IP` |
| 每 IP 限流 | 15 个 / 10 分钟 | `RATE_LIMIT_JOBS` / `RATE_LIMIT_WINDOW_SECONDS` |
| 任务记录上限 | 100 | `MAX_JOBS` |

完整环境变量见 [backend/.env.example](backend/.env.example)。

## API 摘要

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/api/health` | 服务状态、平台、PyInstaller 版本、当前限制与队列统计 |
| `GET` | `/api/libraries` | 内置自动适配库目录（import 名 → PyPI 包名、是否自动收集、是否重型库） |
| `POST` | `/api/jobs` | 提交转换任务（`multipart/form-data`：`code` 或 `source_file`、`filename`、`options` JSON、`icon`、`data_files` + `data_paths`） |
| `GET` | `/api/jobs/{id}` | 任务快照（状态、进度、日志、结果或错误） |
| `GET` | `/api/jobs/{id}/events` | SSE 事件流：`progress` / `log` / `done`，支持 `after` 与 `Last-Event-ID` |
| `GET` | `/api/jobs/{id}/download` | 下载产物（`Content-Disposition: attachment`） |
| `DELETE` | `/api/jobs/{id}` | 删除已结束任务及其产物 |
| `GET` | `/docs` | 交互式 OpenAPI 文档 |

错误统一返回：

```json
{
  "error": {
    "code": "SYNTAX_ERROR",
    "message": "第 2 行语法错误：请检查该行附近的括号、引号、冒号或缩进",
    "hint": "请修正标注行附近的代码后重新提交。",
    "detail": "SyntaxError: invalid syntax (line 2, column 5)",
    "line": 2,
    "column": 5,
    "source_line": "if x"
  }
}
```

## 部署

- **前端 → GitHub Pages**：运行 `scripts/deploy-pages.ps1` 将 `frontend/` 发布到 `gh-pages` 分支，并在仓库 Pages 设置中选择该分支即可；当前线上地址为 `https://githug3x.github.io/onlinepy2exe-tool/`。若账号令牌具备 `workflow` 权限，也可把 `deploy/workflows/pages.yml` 复制到 `.github/workflows/` 使用 Actions 自动发布。
- **后端 → Windows 主机**：详见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)，包含虚拟环境、环境变量、Caddy HTTPS 反向代理、NSSM/任务计划程序常驻、防火墙与安全建议。
- **关于 `onlinepy2exe-tool.github.io`**：GitHub Pages 的 `*.github.io` 域名由 GitHub 账号/组织名决定。要使用 `https://onlinepy2exe-tool.github.io`，需要拥有名为 `onlinepy2exe-tool` 的 GitHub 账号或组织，并创建同名仓库 `onlinepy2exe-tool.github.io`。当前部署账号为 `githug3x`，因此线上地址为 `https://githug3x.github.io/onlinepy2exe-tool/`；迁移步骤见部署文档。

## 安全说明

- 依赖分析仅解析 `ast`，不会执行用户源码。
- PyInstaller 在分析/打包依赖时可能执行第三方包的构建钩子，因此**不要**把公共构建节点当作可信代码沙箱。生产环境建议：专用 Windows 主机或虚拟机、低权限账户、仅开放必要出站网络、限制 CPU/内存/磁盘、定期清理 `WORK_ROOT`。
- 后端不保存数据库记录，任务元数据在内存中，源码在构建结束或失败后立即删除；仅产物保留至 TTL。
- 生产部署请使用 HTTPS，并把 `ALLOWED_ORIGINS` 限制为你的前端域名（例如 `https://githug3x.github.io` 或 `https://onlinepy2exe-tool.github.io`）。

## 文档

- [使用说明 docs/USER_GUIDE.md](docs/USER_GUIDE.md)
- [部署指南 docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)
