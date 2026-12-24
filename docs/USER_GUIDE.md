# Py2EXE Online 使用说明

本文档面向使用本工具打包 Python 脚本的用户，覆盖界面操作、构建选项、依赖适配、附加数据、错误处理与 API 调用。部署相关内容见 [DEPLOYMENT.md](DEPLOYMENT.md)。

---

## 1. 工作原理与前置条件

Py2EXE Online 由两部分组成：

| 部分 | 作用 | 运行位置 |
| --- | --- | --- |
| 前端工作台 | 输入代码、配置选项、展示进度与下载按钮 | 任意现代浏览器（可托管在 GitHub Pages） |
| 构建后端 | 语法校验、依赖分析、pip 安装、PyInstaller 打包 | **必须运行在 Windows 主机上** 才能生成 `.exe` |

使用前请确认页面右上角状态为 **“服务在线”**。如果显示“未配置服务”或“服务未连接”，点击状态按钮或齿轮图标，在“转换服务设置”中填入构建后端的 HTTPS 地址并点击“测试连接”。

> GitHub Pages 只能托管静态页面，无法直接运行 PyInstaller。线上页面需要连接一台部署好的 Windows 构建节点，普通用户无需在本地安装 Python。

---

## 2. 界面导览

1. **顶部导航**：服务状态、转换服务设置、页面锚点导航。
2. **服务提示条**：当服务未配置、无法连接或节点不是 Windows / 未安装 PyInstaller 时给出说明与快捷操作。
3. **转换工作台（左侧）**：
   - “粘贴代码”与“上传 .py 文件”两个标签页；
   - 代码编辑器（带行号、字符统计、源文件名、Tab 缩进、`Ctrl + Enter` 快捷转换）；
   - 内联语法错误提示（行号、列号、出错行、定位按钮）；
   - 依赖预览（本地快速预估，最终以构建节点分析为准）。
4. **构建配置（右侧）**：基础设置、高级设置、附加数据文件、开始转换按钮。
5. **任务面板（右侧顶部，提交后出现）**：实时进度、阶段步骤、当前日志、成功/失败结果与下载按钮、完整构建日志。
6. **页面下方**：三步使用说明、能力介绍、常见库列表、服务限制与 FAQ。

---

## 3. 提交 Python 代码

### 3.1 粘贴代码

1. 打开“粘贴代码”标签页。
2. 将 Python 代码粘贴进编辑器，或点击“载入示例”快速体验。
3. 在编辑器底部“源文件名”中填写脚本名（默认 `main.py`，会自动补全 `.py` 并清理非法字符）。
4. 点击 **开始转换**，或按 `Ctrl + Enter`（macOS 为 `Cmd + Enter`）。

### 3.2 上传文件

- 切换到“上传 .py 文件”，点击上传区选择文件，或把文件拖入上传区 / 直接拖进编辑器。
- 支持 `.py`、`.pyw`；单文件上限默认 **256 KB**。
- 自动识别 UTF-8（含 BOM）与 GBK/GB18030 编码，中文注释不会乱码。
- 上传后会载入编辑器，仍可继续修改代码与源文件名。
- 仅支持单文件脚本；多文件项目请先合并，或把被导入的模块改成内联代码。相对导入（`from . import x`）不会被解析为第三方依赖。

### 3.3 代码校验

提交时先做静态语法校验（不执行代码）：

- 空代码、二进制内容、超限大小会被直接拒绝；
- 语法错误会返回精确到行、列的中文提示，并在编辑器下方展示出错行与 `^` 标记；点击“定位到出错行”可选中对应代码；
- 常见提示包括：括号未闭合、括号类型不匹配、引号未闭合、三引号未闭合、缺少冒号、缩进错误、非法字符（中文标点/全角空格）、`return` 不在函数内等。

---

## 4. 构建配置详解

所有选项都会随任务一起提交给后端；后端会再次校验与清理，不能通过选项注入额外命令行参数。

### 4.1 基础设置

| 界面选项 | 默认 | 对应行为 | 说明 |
| --- | --- | --- | --- |
| 输出名称 | 留空 = 源文件名 | `--name` | 生成的可执行文件基本名；非法字符会被替换为 `_`，Windows 保留名（CON、NUL 等）会自动加前缀 `_`，最长 60 字符 |
| 窗口类型 | 控制台 | `--console` / `--windowed` | “无控制台 GUI”适合 tkinter、PyQt 等图形程序，不弹出黑色命令行窗口；纯脚本请保持“控制台”，否则 `print` 不可见 |
| 打包方式 | 单文件 | `--onefile` / `--onedir` | 单文件生成一个 `.exe`；文件夹模式生成目录并压缩为 `<名称>-windows.zip`，解压后运行目录内 exe |
| 程序图标 | 无 | `--icon` | 仅支持标准 Windows `.ico`（文件头 `00 00 01 00`），默认上限 512 KB；PNG 改扩展名无效 |
| 自动安装缺失依赖 | 开 | `pip install --target` | 关闭后仅使用构建节点已有库；缺失依赖会在结果中标记为“缺失”并可能构建失败 |
| 请求管理员权限（UAC） | 关 | `--uac-admin` | 仅 Windows 生效；程序启动时弹出 UAC 提权提示 |
| 清理构建缓存 | 开 | `--clean` | 构建前清理 PyInstaller 缓存，避免旧缓存干扰 |

### 4.2 高级设置

| 界面选项 | 对应行为 | 说明 |
| --- | --- | --- |
| 文件版本 / 产品版本 | `--version-file` | 1–4 段数字，例如 `1.2.3.0`；每段 ≤ 65535；产品版本留空时跟随文件版本 |
| 产品名称 / 公司 / 描述 / 版权 | `--version-file` | 写入 Windows 文件属性 → 详细信息；留空时使用输出名称与默认值；仅 Windows 生效 |
| 隐藏导入 | `--hidden-import` | 每行或逗号分隔的模块路径，例如 `win32timezone`、`pkg.submodule`；用于 PyInstaller 无法静态发现的导入（动态导入、插件、部分可选依赖） |
| 强制收集完整包 | `--collect-all` | 收集包的子模块、数据文件与二进制，例如 `customtkinter`、`ttkbootstrap`；`customtkinter`、`ttkbootstrap` 检测到时会自动加入 |
| 额外依赖 | `pip install` | PyPI 包名，可带版本号或 extras，例如 `requests==2.32.3`、`openpyxl>=3.1`、`uvicorn[standard]`；多个版本约束可用逗号连接（如 `Pillow>=10,<12`）；**不支持** URL、git 地址、本地路径、`-r` 等 pip 参数 |
| 字节码优化级别 | `--optimize` | `0` 默认；`1` 移除断言；`2` 额外移除文档字符串。部分依赖可能不兼容优化级别 2，优先使用 0 |

> 选项会自动保存在当前浏览器的 `localStorage` 中（不包含图标与附加数据文件）；点击“恢复默认”可清空并还原。

### 4.3 附加数据文件

用于把配置文件、模板、图片、模型等资源随程序一起打包。

1. 展开“附加数据文件”，点击“添加数据文件”，可一次选择多个文件。
2. 每个文件可编辑“目标路径”，即打包后的相对路径，例如：
   - `config.json` → 运行时位于资源根目录；
   - `assets/logo.png` → 运行时位于 `assets/logo.png`。
3. 路径必须是相对路径，不能包含 `..`、盘符、绝对路径或 Windows 非法字符；目标路径不能重复。
4. 默认限制：最多 8 个文件，单文件 ≤ 2 MB，合计 ≤ 6 MB。

运行时读取方式（同时兼容单文件与文件夹模式）：

```python
import os
import sys

def resource_path(relative_path: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative_path)

with open(resource_path("config.json"), "r", encoding="utf-8") as fh:
    ...
```

> 单文件模式下 PyInstaller 会把资源解压到临时目录（`sys._MEIPASS`）；文件夹模式下资源位于 exe 同级目录，`sys._MEIPASS` 不存在，因此需要用 `getattr` 回退到 `__file__` 所在目录。

---

## 5. 依赖自动适配

### 5.1 检测流程

1. 使用 `ast` 解析所有 `import x`、`import x.y as z`、`from x import y`、`importlib.import_module("x")`、`__import__("x")`。
2. 跳过 Python 标准库（`sys.stdlib_module_names` + 内置模块）以及本地模块（源文件名对应的模块名、`main`）。
3. 将 import 名映射为 PyPI 发行包名。例如：
   - `PIL` → `Pillow`
   - `cv2` → `opencv-python`
   - `sklearn` → `scikit-learn`
   - `bs4` → `beautifulsoup4`
   - `yaml` → `PyYAML`
   - `Crypto` → `pycryptodome`
   - `docx` → `python-docx`
   - `fitz` → `PyMuPDF`
   - `win32api` / `win32con` / `win32gui` / `pythoncom` 等 → `pywin32`
   - `serial` → `pyserial`
   - `google.generativeai` → `google-generativeai`；`from google import genai` → `google-genai`
4. 对每个依赖：
   - 构建节点已可导入 → 直接使用（结果中标记“已安装”）；
   - 未安装且开启自动安装 → `pip install --target <job>/deps <包名>` 安装到任务隔离目录（结果中标记“自动安装”）；
   - 未安装且关闭自动安装 → 标记“缺失”并给出警告。
5. 对 `customtkinter`、`ttkbootstrap` 自动追加 `--collect-all`，确保主题与资源文件被打包。
6. 额外依赖始终按用户填写的规格安装到任务隔离目录，可覆盖自动检测的版本。

### 5.2 内置映射覆盖的常见库（节选）

- **GUI**：customtkinter、ttkbootstrap、PyQt5、PyQt6、PySide2、PySide6、wxPython、Kivy、pygame、pyglet、tkinter（标准库）
- **数据/科学**：numpy、pandas、scipy、matplotlib、seaborn、plotly、scikit-learn、scikit-image、statsmodels、sympy、networkx、xgboost、lightgbm、polars、duckdb
- **网络/Web**：requests、httpx、aiohttp、urllib3、websockets、python-socketio、Flask、FastAPI、uvicorn、Django、Jinja2、SQLAlchemy、pydantic、pymongo、redis、psycopg2-binary、PyMySQL、mysql-connector-python、pyzmq、grpcio、paramiko、scapy
- **文档/图像**：Pillow、opencv-python、PyMuPDF、pypdf、pdfplumber、reportlab、python-docx、python-pptx、openpyxl、xlrd、XlsxWriter、qrcode、python-barcode、pytesseract
- **安全/解析**：cryptography、pycryptodome、PyNaCl、PyJWT、passlib、bcrypt、PyYAML、beautifulsoup4、lxml、python-dotenv、python-dateutil
- **Windows/自动化**：pywin32、pyserial、pyusb、psutil、gputil、watchdog、python-magic、pyautogui、pynput、keyboard、mouse、pyperclip、comtypes、pywinauto、selenium、playwright
- **CLI/工具**：rich、tqdm、click、typer、colorama、tabulate、loguru、schedule、emoji、jieba、pypinyin、six、setuptools
- **AI/ML**：openai、anthropic、google-generativeai、google-genai、transformers、torch、tensorflow、keras、nltk、spacy、gensim

完整列表可在运行时访问 `GET /api/libraries` 查看。

### 5.3 未收录库或特殊依赖

- 若依赖预览/构建日志提示“无法自动识别模块 xxx”或“缺少依赖模块 xxx”：
  - 在“高级设置 → 额外依赖”中填写 PyPI 包名（可带版本号）；
  - 若模块是某个包的子模块或动态导入，同时在“隐藏导入”中填写模块路径；
  - 若包需要额外数据文件（主题、字体、模板），在“强制收集完整包”中填写其 import 名。
- 以下库需要外部程序或浏览器，**不会**随 exe 打包，需要在目标机器另行安装：
  - `pytesseract` → 需要 Tesseract-OCR；
  - `selenium` → 需要浏览器与对应 WebDriver；
  - `playwright` → 需要另外安装浏览器内核；
  - `pyaudio` 等需要 C 扩展的库 → 若当前 Python 版本没有预编译 wheel，pip 会尝试本地编译并失败，请更换版本或替代库。
- 大型库（torch、tensorflow、transformers、pandas、scipy、PyQt 等）会显著增加构建时间与产物体积，建议：
  - 使用“文件夹 ZIP”模式；
  - 确认产物大小未超过 512 MB；
  - 在构建超时（默认 420 秒）内完成，必要时由管理员调整 `BUILD_TIMEOUT_SECONDS` 与 `MAX_ARTIFACT_BYTES`。

---

## 6. 转换进度与结果

### 6.1 阶段说明

| 阶段 | 进度区间（约） | 说明 |
| --- | --- | --- |
| 排队 `queued` | 0% | 等待空闲构建线程；页面显示排队位置 |
| 校验 `validate` | 4% | 校验代码语法、文件名与构建选项 |
| 分析 `analyze` | 10–16% | 静态解析 import，生成依赖计划 |
| 依赖 `install` | 22–48% | `pip install --target` 安装缺失依赖与额外依赖 |
| 打包 `build` | 55–90% | 调用 PyInstaller，实时回传日志与阶段进度 |
| 产物 `collect` | 94–100% | 移动/压缩产物、计算大小与 SHA-256、清理中间文件 |

任务面板提供：

- 百分比进度条、已用时；
- 五个阶段步骤（校验 / 分析 / 依赖 / 打包 / 产物）；
- 当前最新日志一行，展开“构建日志”可查看完整 pip 与 PyInstaller 输出；
- 断线时自动重连 SSE（携带 `Last-Event-ID`），并有 2.5 秒快照轮询兜底，不会因短暂断网丢失结果。

### 6.2 成功结果

- 文件名、大小、构建耗时、平台标识；
- SHA-256 摘要（点击复制按钮复制完整值，可用于校验下载文件完整性）；
- 依赖列表及处理方式（已安装 / 自动安装 / 缺失）；
- 构建提示（重型库、非 Windows 节点、外部依赖说明等）；
- **下载按钮**：直接下载 `.exe` 或 `.zip`；
- 下载链接有效期（默认 1 小时），到期后任务与产物自动清理；
- “再转一个”隐藏当前结果面板并返回编辑器；“查看构建日志”展开日志。

### 6.3 校验下载文件（可选）

```powershell
Get-FileHash .\hello.exe -Algorithm SHA256
```

将输出与结果面板中的 SHA-256 对比即可。

---

## 7. 错误处理手册

任务失败时，面板会展示错误标题、说明、处理建议与可展开的技术详情；构建类错误会自动展开日志。

| 错误码 | 常见原因 | 处理方式 |
| --- | --- | --- |
| `SYNTAX_ERROR` | 括号/引号未闭合、缺少冒号、缩进错误、中文标点等 | 按行号提示修正代码；点击“定位到出错行”直接选中 |
| `INVALID_INPUT` | 空代码、二进制内容、无法识别编码 | 确认文件为文本 `.py` 并另存为 UTF-8 |
| `UNSUPPORTED_FILE` | 上传的不是 `.py` / `.pyw` | 修改扩展名或改为粘贴代码 |
| `CODE_TOO_LARGE` | 源码超过 256 KB | 精简代码或拆分项目 |
| `INVALID_OPTIONS` | 版本号格式错误、模块名/包名非法、路径非法、选项未知、数量超限 | 按提示修正高级设置或附加数据目标路径 |
| `INVALID_ICON` / `ICON_TOO_LARGE` | 非标准 `.ico`、文件损坏或超过 512 KB | 用图像工具重新导出多尺寸 `.ico` 并压缩 |
| `DATA_FILE_TOO_LARGE` | 附加数据单文件 > 2 MB 或合计 > 6 MB | 压缩/拆分数据文件 |
| `DEPENDENCY_INSTALL_FAILED` | 包名或版本不存在、无当前 Python 版本的 wheel、需要 C++ 编译、节点无法访问 PyPI | 检查包名/版本；换用有 wheel 的版本；稍后重试；查看日志中 pip 的具体报错 |
| `MISSING_DEPENDENCY` | PyInstaller 分析时缺少模块 | 在“额外依赖”填 PyPI 包名，或在“隐藏导入”补模块路径 |
| `BUILD_FAILED` | 打包失败、内存不足、磁盘不足、递归过深、未生成预期产物 | 展开日志看最后几十行；减少大型依赖；添加隐藏导入；稍后重试 |
| `BUILD_TIMEOUT` | 依赖安装或打包超过时限 | 减少依赖、改用文件夹模式、稍后重试 |
| `ARTIFACT_TOO_LARGE` | 产物超过 512 MB | 移除大型库（torch/tensorflow 等）或改用文件夹模式 |
| `RATE_LIMITED` | 同一 IP 短时间提交过多 | 等待限流窗口结束（默认 10 分钟 15 个） |
| `TOO_MANY_ACTIVE_JOBS` | 同一 IP 已有 2 个进行中的任务 | 等当前任务完成 |
| `SERVER_BUSY` | 队列已满或节点繁忙 | 稍后重试 |
| `JOB_NOT_FOUND` / `ARTIFACT_EXPIRED` | 任务或产物已过期清理（默认 1 小时） | 重新提交转换 |
| `JOB_NOT_READY` | 任务尚未完成就请求下载 | 等待完成 |
| `NETWORK_ERROR` | 浏览器无法连接后端或连接中断 | 检查服务地址与网络；HTTPS 页面必须连接 HTTPS 后端 |
| `PYINSTALLER_UNAVAILABLE` | 构建节点未安装 PyInstaller | 管理员执行 `pip install -r backend/requirements.txt` 并重启后端 |

---

## 8. 常见问题（FAQ）

**Q1：为什么“开始转换”按钮是灰色的？**
A：按钮仅在服务状态为“服务在线”时可用。若状态是“未配置服务”“服务未连接”或“节点受限”，请点击右上角状态/齿轮图标检查服务地址与构建节点平台（需要 Windows 且已安装 PyInstaller）。

**Q2：无控制台 GUI 模式生成的程序双击没反应？**
A：GUI 模式不会显示命令行窗口，异常也不会打印到控制台。请先切换到“控制台”模式构建并运行，查看报错；确认无误后再改为“无控制台 GUI”。

**Q3：为什么生成的文件不是 `.exe`？**
A：构建节点不是 Windows。PyInstaller 只能生成当前系统的可执行文件；请把后端部署到 Windows 主机。结果面板和平台徽标会明确提示。

**Q4：为什么图标或版本信息没有生效？**
A：确认图标是标准 `.ico`；版本信息与 UAC 仅在 Windows 节点生效；在 Linux/macOS 节点会被忽略。

**Q5：依赖明明装了，为什么还是提示缺少模块？**
A：常见于动态导入（`importlib.import_module(name)` 使用变量）、插件式加载或包内可选子模块。请在“隐藏导入”中列出模块路径，或添加“强制收集完整包”。

**Q6：如何读取附加数据文件？**
A：见 4.3 节的 `resource_path()` 示例。

**Q7：产物能保存多久？可以重复下载吗？**
A：在有效期内（默认 1 小时）可以重复点击下载；过期后任务记录与文件会被清理，需要重新构建。刷新页面后任务面板不会恢复，请及时下载。

**Q8：可以上传多个 Python 文件吗？**
A：当前限制为单文件脚本，但可以附加非代码的数据文件。多文件项目请合并成一个入口脚本，或使用“额外依赖”方式打包成库后导入（不推荐用于私有代码）。

**Q9：代码会被保存或用于其他用途吗？**
A：不会。后端仅在构建期间把代码写入任务临时目录，构建结束或失败后立即删除；不写数据库、不记录源码内容。详见第 10 节。

---

## 9. API 使用

后端提供 OpenAPI 文档：`<API_BASE>/docs`（Swagger UI）与 `/openapi.json`。

### 9.1 提交任务

`POST /api/jobs`，`Content-Type: multipart/form-data`：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `code` | 文本 | 与 `source_file` 二选一 | Python 源码；`source_file` 存在时优先使用文件 |
| `source_file` | 文件 | 二选一 | `.py` / `.pyw`，大小 ≤ `max_code_bytes` |
| `filename` | 文本 | 否 | 源文件名（粘贴代码时使用），默认 `main.py` |
| `options` | JSON 字符串 | 否 | 构建选项，字段见 4 节；未知字段会被拒绝 |
| `icon` | 文件 | 否 | `.ico` 图标 |
| `data_files` | 文件（可多个） | 否 | 附加数据文件，按顺序对应 `data_paths` |
| `data_paths` | JSON 字符串数组 | 否 | 每个附加数据文件的目标相对路径；缺省时使用原文件名 |

返回 `202 Accepted`：

```json
{
  "job_id": "5dfc8ff4f6d14c02b5f3a661b2b3d869",
  "status": "queued",
  "stream_url": "/api/jobs/5dfc8ff4f6d14c02b5f3a661b2b3d869/events",
  "status_url": "/api/jobs/5dfc8ff4f6d14c02b5f3a661b2b3d869"
}
```

### 9.2 SSE 事件格式

```text
id: 1
event: progress
data: {"seq":1,"type":"progress","timestamp":1798106229.4,"stage":"queued","progress":0,"message":"任务已进入队列，等待构建节点…","level":"info"}

id: 4
event: log
data: {"seq":4,"type":"log","timestamp":1798106231.2,"message":"[pip] Successfully installed six-1.17.0","level":"log"}

id: 9
event: done
data: {"seq":9,"type":"done","timestamp":1798106241.0,"status":"succeeded","result":{"filename":"hello.exe","size":8388608,"sha256":"...","artifact_type":"exe","platform":"windows","exe_name":"hello","onefile":true,"source_name":"hello.py","dependencies":[...],"warnings":[],"notes":[],"build_seconds":11.7,"expires_at":1798109841.0,"download_url":"/api/jobs/.../download"}}
```

- 重连时可携带 `Last-Event-ID` 头或 `?after=<seq>` 查询参数，只接收更大的 `seq`。
- 失败时 `done` 事件为 `{"status":"failed","error":{...}}`，格式同第 7 节错误对象。
- 心跳为注释行 `: ping`，每 15 秒一次。

### 9.3 Python 客户端示例

```python
import json
import time

import httpx

BASE = "http://127.0.0.1:8000"

with httpx.Client(timeout=60) as client:
    resp = client.post(
        f"{BASE}/api/jobs",
        data={
            "code": "import sys\nprint('hello', sys.argv[1:])\n",
            "filename": "hello.py",
            "options": json.dumps({"exe_name": "hello", "console": True, "onefile": True}),
        },
    )
    resp.raise_for_status()
    job_id = resp.json()["job_id"]
    print("job:", job_id)

    result = None
    with client.stream("GET", f"{BASE}/api/jobs/{job_id}/events") as stream:
        event_name = None
        for line in stream.iter_lines():
            if line.startswith("event: "):
                event_name = line[7:]
            elif line.startswith("data: "):
                payload = json.loads(line[6:])
                if event_name == "progress":
                    print(f"[{payload['progress']:3d}%] {payload['message']}")
                elif event_name == "done":
                    if payload["status"] == "succeeded":
                        result = payload["result"]
                    else:
                        raise SystemExit(f"build failed: {payload['error']}")

    assert result is not None
    data = client.get(f"{BASE}{result['download_url']}").content
    with open(result["filename"], "wb") as fh:
        fh.write(data)
    print("downloaded", result["filename"], len(data), "bytes")
```

---

## 10. 安全与隐私

- **静态分析不执行源码**：依赖检测阶段只解析 `ast`，不导入、不运行用户代码。
- **构建过程的固有风险**：PyInstaller 会分析依赖包并可能执行第三方包的钩子；`pip install` 也会执行包的构建后端。公共部署必须把构建节点放在隔离环境（专用主机/虚拟机/低权限账户/受限网络），不要在其上存放敏感数据。
- **文件生命周期**：源码、依赖目录与 PyInstaller 中间文件在任务结束或失败时立即删除；仅保留最终产物，TTL 到期后删除；服务端不记录源码到日志或数据库。
- **输入隔离**：所有文件名、包名、模块名、目标路径、版本号都经过白名单校验与清理；子进程参数以数组传递，不经过 shell；每个任务使用独立 UUID 目录。
- **建议**：不要在公共节点上打包包含密钥、Token 或个人隐私数据的代码；下载后可用 SHA-256 校验完整性；生产环境启用 HTTPS 并限制 `ALLOWED_ORIGINS`。

---

## 11. 默认限制速查

| 项目 | 默认值 |
| --- | --- |
| 代码大小 | 256 KB |
| 附加数据文件 | ≤ 8 个；单文件 ≤ 2 MB；合计 ≤ 6 MB |
| 图标 | ≤ 512 KB，仅 `.ico` |
| 自动处理的第三方依赖 | ≤ 20 个 |
| 额外依赖 / 隐藏导入 / 强制收集 | 10 / 30 / 15 项 |
| 依赖安装超时 / 构建超时 | 240 秒 / 420 秒 |
| 产物大小上限 | 512 MB |
| 产物保留时间 | 1 小时 |
| 并发构建（全局） | 1 |
| 每 IP 同时任务数 | 2 |
| 每 IP 限流 | 15 个 / 10 分钟 |

实际生效值以页面“服务限制”区域（来自 `/api/health`）为准。
