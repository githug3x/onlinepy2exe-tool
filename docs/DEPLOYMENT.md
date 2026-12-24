# Py2EXE Online 部署指南

本文档说明如何部署：

1. 静态前端 → **GitHub Pages**（`frontend/` 目录）；
2. 转换后端 → **Windows 构建节点**（FastAPI + PyInstaller，生成 `.exe`）；
3. 将两者连接，并说明 `onlinepy2exe-tool.github.io` 域名的配置条件。

> 如果不想维护服务器，当前线上采用的 **Cloudflare Pages Functions + GitHub Actions Windows Runner** 免费方案见 [CLOUDFLARE_FREE_DEPLOY.md](CLOUDFLARE_FREE_DEPLOY.md)。

---

## 1. 先理解两个硬约束

### 1.1 GitHub Pages 只能托管静态文件

GitHub Pages 不执行 Python、不运行后台进程，也无法运行 PyInstaller。因此：

- `frontend/` 可以完整部署到 GitHub Pages；
- `POST /api/jobs` 等接口必须由一台独立运行的 **Windows 构建节点** 提供；
- 页面右上角“转换服务设置”用于填写该节点的 HTTPS 地址（也支持在 `frontend/config.js` 中预设 `apiBase`）。

用户侧仍然不需要安装任何环境：用户只需要浏览器，构建节点由部署者维护。

### 1.2 PyInstaller 不能跨平台生成 `.exe`

PyInstaller 生成的是**当前运行平台**的可执行文件：

- Windows 节点 → Windows `.exe`（本项目目标）；
- Linux 节点 → ELF 可执行文件；
- macOS 节点 → Mach-O 可执行文件。

因此后端必须部署在 Windows 10/11 或 Windows Server 2019+ 上。前端会读取 `/api/health` 的 `platform` 字段，非 Windows 节点会显示警告并禁用转换按钮。Linux Docker 镜像不在本项目的 Windows `.exe` 支持范围内。

---

## 2. 部署前端到 GitHub Pages

### 2.1 方式 A：发布 `gh-pages` 分支（当前采用，兼容性最好）

项目提供 [`scripts/deploy-pages.ps1`](../scripts/deploy-pages.ps1)：把 `frontend/` 的全部静态文件复制到一个临时仓库，提交为 `gh-pages` 分支并推送，不污染 `main` 历史。

```powershell
cd online-py2exe
# 首次：创建仓库并推送 main（当前账号令牌无 workflow 权限时，不要提交 .github/workflows）
gh repo create onlinepy2exe-tool --public --source=. --remote=origin --push

# 发布前端到 gh-pages 分支
powershell -ExecutionPolicy Bypass -File scripts\deploy-pages.ps1

# 启用 Pages，来源为 gh-pages 分支根目录
'{"source":{"branch":"gh-pages","path":"/"}}' | Out-File -Encoding ascii pages.json
gh api -X POST repos/githug3x/onlinepy2exe-tool/pages --input pages.json
Remove-Item pages.json
```

若仓库已启用过 Pages，改用 `PUT` 更新来源。也可以直接在网页操作：**Settings → Pages → Build and deployment → Source: Deploy from a branch → Branch: `gh-pages` / `(root)` → Save**。

发布结果：`https://githug3x.github.io/onlinepy2exe-tool/`。每次修改 `frontend/` 后重新运行 `scripts/deploy-pages.ps1` 即可更新。

### 2.2 方式 B：GitHub Actions 工作流模板

[`deploy/workflows/pages.yml`](../deploy/workflows/pages.yml) 是等价的 Actions 发布模板，[`deploy/workflows/ci.yml`](../deploy/workflows/ci.yml) 是后端单元测试 + 真实 PyInstaller 构建测试模板。GitHub 要求推送 `.github/workflows/` 的 OAuth 令牌具备 `workflow` 权限；当前开发令牌只有 `repo` 权限，因此模板放在 `deploy/workflows/` 中。若你的令牌具备 `workflow` 权限：

```powershell
New-Item -ItemType Directory -Force .github\workflows | Out-Null
Copy-Item deploy\workflows\pages.yml .github\workflows\pages.yml
Copy-Item deploy\workflows\ci.yml .github\workflows\ci.yml
git add .github\workflows
git commit -m "ci: enable Pages deployment and backend tests"
git push
```

然后在 **Settings → Pages → Source** 选择 **GitHub Actions**。推送涉及 `frontend/**` 的改动时自动发布；`ci.yml` 会在 `windows-latest` 上运行单元测试和真实构建测试。

> 注意：`gh-pages` 分支发布与 Actions 发布不要同时启用，二选一即可。当前线上站点使用方式 A（`gh-pages` 分支）。

### 2.3 预设后端地址（可选）

`frontend/config.js` 默认：

```js
window.PY2EXE_CONFIG = {
  apiBase: "",
};
```

- 留空：页面与后端同源时自动使用当前源；在 GitHub Pages 上留空则显示“未配置服务”。
- 预设为 `https://py2exe.example.com`：所有访问者无需手动配置即可连接该构建节点。
- 用户在本机“转换服务设置”中保存的地址优先于 `config.js`（保存在浏览器 `localStorage`）。

修改 `config.js` 后提交并推送即可重新发布。

---

## 3. 关于域名 `onlinepy2exe-tool.github.io`

GitHub Pages 的 `*.github.io` 域名由 **GitHub 账号/组织名** 决定：

| 仓库 | Pages 地址 |
| --- | --- |
| `onlinepy2exe-tool/onlinepy2exe-tool.github.io` | `https://onlinepy2exe-tool.github.io/` |
| `githug3x/onlinepy2exe-tool` | `https://githug3x.github.io/onlinepy2exe-tool/` |

要使用 `https://onlinepy2exe-tool.github.io`，必须满足：

1. 拥有名为 **`onlinepy2exe-tool`** 的 GitHub 账号或组织；
2. 在该账号/组织下创建仓库 **`onlinepy2exe-tool.github.io`**；
3. 把本项目的 `frontend/`（或整个仓库）推送到该仓库的 `main` 分支；
4. 在仓库 **Settings → Pages** 中选择 **GitHub Actions**（或 `main` 分支根目录，若只推送 `frontend/` 内容）；
5. 等待发布完成，访问 `https://onlinepy2exe-tool.github.io/`。

说明：

- `onlinepy2exe-tool.github.io` 是用户/组织站点的**默认域名**，不需要也不能通过添加 `CNAME` 文件把 `githug3x/onlinepy2exe-tool` 指向它。`CNAME` 仅用于你自己的独立域名（例如 `py2exe.example.com`），且该域名需要能通过 DNS 解析到 GitHub Pages。
- 本项目当前由 `githug3x` 账号发布，因此实际线上地址为 `https://githug3x.github.io/onlinepy2exe-tool/`。若之后创建了 `onlinepy2exe-tool` 组织，只需将仓库迁移/镜像到 `onlinepy2exe-tool/onlinepy2exe-tool.github.io`，把 `pages.yml` 原样放入即可；页面使用相对资源路径，无需修改代码。
- 如果未来绑定自定义域名，在 `frontend/` 下新增 `CNAME` 文件，内容为你的域名（一行），并在 DNS 服务商处配置 `CNAME` 记录指向 `<owner>.github.io`；同时把该自定义域名加入后端 `ALLOWED_ORIGINS`。

---

## 4. 部署 Windows 构建节点

### 4.1 建议配置

| 项目 | 建议 |
| --- | --- |
| 操作系统 | Windows 10/11 x64 或 Windows Server 2019+ |
| CPU / 内存 | 至少 2 vCPU / 4 GB；打包 torch、tensorflow 等建议 4 vCPU / 8 GB 以上 |
| 磁盘 | 至少 20 GB 可用空间（PyInstaller 缓存与临时依赖较占空间） |
| Python | 64 位 Python 3.12 或 3.13（开发环境使用 3.13.17 + PyInstaller 6.22.3 验证通过）；安装时勾选 **tcl/tk and IDLE**，否则 tkinter 程序无法打包 |
| 网络 | 构建节点需能访问 PyPI（或内部镜像）；对公网只暴露 HTTPS（443） |
| 域名 | 一个解析到该服务器公网 IP 的域名（用于 HTTPS 证书；也可用可信内网证书） |

### 4.2 安装与启动

```powershell
# 1. 获取代码
cd C:\apps
git clone https://github.com/githug3x/onlinepy2exe-tool.git
cd online-py2exe

# 2. 创建虚拟环境并安装依赖（生产不需要 requirements-dev.txt）
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# 3. 配置环境变量
Copy-Item backend\.env.example backend\.env
notepad backend\.env

# 4. 前台试运行
cd backend
..\.venv\Scripts\python.exe run.py
```

默认监听 `0.0.0.0:8000`，访问 `http://127.0.0.1:8000/api/health` 应返回 `"status": "ok"` 且 `"platform": "windows"`、`"pyinstaller_ready": true`。

`run.py` 会读取环境变量 `HOST`、`PORT`、`RELOAD`；其余配置由 `backend/app/config.py` 从环境变量或 `backend/.env` 读取（进程环境变量优先于 `.env`）。

### 4.3 推荐的生产环境配置（`backend/.env`）

```dotenv
# 仅监听本机回环，由 Caddy/Nginx 终止 HTTPS 后反向代理
HOST=127.0.0.1
PORT=8000
RELOAD=false

# 任务目录（建议放在空间充足的独立磁盘/目录，并限制账户权限）
WORK_ROOT=C:\py2exe-work

# 并发与超时
MAX_CONCURRENT_BUILDS=1
PIP_TIMEOUT_SECONDS=240
BUILD_TIMEOUT_SECONDS=420
JOB_TTL_SECONDS=3600

# 限制（可按机器配置调整）
MAX_CODE_BYTES=262144
MAX_DATA_FILES=8
MAX_DATA_FILE_BYTES=2097152
MAX_DATA_TOTAL_BYTES=6291456
MAX_ICON_BYTES=524288
MAX_ARTIFACT_BYTES=536870912
MAX_ACTIVE_JOBS_PER_IP=2
RATE_LIMIT_JOBS=15
RATE_LIMIT_WINDOW_SECONDS=600

# 只允许你的前端来源（逗号分隔，不要带路径与末尾斜杠）
ALLOWED_ORIGINS=https://githug3x.github.io,https://onlinepy2exe-tool.github.io

# 在可信反向代理（Caddy/Nginx）之后设为 true，限流才能拿到真实客户端 IP
TRUST_PROXY=true
```

注意：

- `ALLOWED_ORIGINS` 必须包含实际访问前端页面的 **Origin**。若前端在 `https://githug3x.github.io/onlinepy2exe-tool/`，Origin 是 `https://githug3x.github.io`；若迁移到 `https://onlinepy2exe-tool.github.io/`，Origin 是 `https://onlinepy2exe-tool.github.io`；自定义域名同理。默认 `*` 便于调试，但生产环境建议收紧，避免被其他站点滥用构建资源。
- `TRUST_PROXY=true` 时后端信任 `X-Forwarded-For` 的第一个地址。**只有**在后端仅监听 `127.0.0.1` 且前面有可信代理时才开启，否则客户端可以伪造 IP 绕过限流。
- `WORK_ROOT` 建议使用绝对路径，且不要放在前端静态目录或 Web 根目录下。

### 4.4 使用 Caddy 提供 HTTPS

Windows 上可使用 [Caddy](https://caddyserver.com/) 自动申请 Let's Encrypt 证书。示例配置见 [`deploy/Caddyfile.example`](../deploy/Caddyfile.example)：

```caddyfile
py2exe.example.com {
    encode zstd gzip
    reverse_proxy 127.0.0.1:8000 {
        flush_interval -1
    }
    header {
        X-Content-Type-Options nosniff
        Referrer-Policy strict-origin-when-cross-origin
    }
}
```

- `flush_interval -1` 确保 SSE 进度事件即时刷新，不被反向代理缓冲。
- 将 `py2exe.example.com` 的 DNS A/AAAA 记录指向服务器公网 IP，并放行防火墙 80/443 端口（Caddy 需要 80 端口完成 ACME 校验）。
- 运行：`caddy run --config Caddyfile`；或注册为 Windows 服务（可用 NSSM / WinSW）。
- 验证：`curl.exe https://py2exe.example.com/api/health`。

Nginx 反向代理的关键配置（如使用 Nginx）：

```nginx
location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_buffering off;          # SSE 必须关闭缓冲
    proxy_read_timeout 600s;
    client_max_body_size 16m;     # 与 MAX_REQUEST_BYTES 匹配
}
```

### 4.5 注册为 Windows 服务（后台常驻）

#### 选项 A：NSSM

```powershell
# 下载 nssm.exe 后，以管理员身份执行
nssm install Py2EXEBackend "C:\apps\online-py2exe\.venv\Scripts\python.exe" "run.py"
nssm set Py2EXEBackend AppDirectory "C:\apps\online-py2exe\backend"
nssm set Py2EXEBackend AppEnvironmentExtra HOST=127.0.0.1 PORT=8000 TRUST_PROXY=true
nssm set Py2EXEBackend AppStdout "C:\apps\online-py2exe\logs\backend.log"
nssm set Py2EXEBackend AppStderr "C:\apps\online-py2exe\logs\backend.err.log"
nssm set Py2EXEBackend AppRotateFiles 1
nssm set Py2EXEBackend Start SERVICE_AUTO_START
nssm start Py2EXEBackend
```

`AppDirectory` 必须是 `backend` 目录（`run.py` 使用 `app.main:app` 导入）。服务账户建议使用专用低权限本地账户，并给 `WORK_ROOT` 与该账户授予修改权限。

#### 选项 B：任务计划程序

创建基本任务 → 触发器“计算机启动时” → 操作“启动程序”：

- 程序：`C:\apps\online-py2exe\.venv\Scripts\python.exe`
- 参数：`run.py`
- 起始于：`C:\apps\online-py2exe\backend`
- 勾选“不管用户是否登录都要运行”“使用最高权限运行”（或按最小权限原则调整）

环境变量可在“系统属性 → 环境变量”中配置，或直接写入 `backend/.env`。

---

## 5. 连接前端与后端

1. 打开已部署的前端页面（如 `https://githug3x.github.io/onlinepy2exe-tool/`）。
2. 点击右上角状态按钮或齿轮 → “转换服务设置”。
3. 输入后端 HTTPS 地址（如 `https://py2exe.example.com`），点击“测试连接”。
4. 状态显示 `连接成功 · Windows · Python 3.x · PyInstaller 6.x` 后点击“保存并应用”。
5. 顶部状态变为“服务在线”，开始转换按钮可用。

> HTTPS 页面无法请求 `http://` 后端（混合内容会被浏览器拦截），`localhost`/`127.0.0.1` 除外。请为后端配置 HTTPS。
>
> 若希望所有访问者开箱即用，把地址写入 `frontend/config.js` 的 `apiBase` 并重新推送发布（见 2.3）。

---

## 6. 上线验证清单

- [ ] `GET https://<backend>/api/health` 返回 `status=ok`、`platform=windows`、`pyinstaller_ready=true`。
- [ ] 浏览器打开前端，状态为“服务在线”，无控制台报错。
- [ ] 载入示例 → 开始转换：能看到进度、阶段步骤、日志；完成后出现下载按钮。
- [ ] 下载 `hello_py2exe.exe`，SHA-256 与页面一致；在 Windows 上双击/命令行运行，输出正常。
- [ ] 测试依赖自动安装：代码 `import six; print(six.__version__)`，结果依赖列表显示 `six · 自动安装`。
- [ ] 测试语法错误：输入 `def broken(:`，编辑器下方与任务面板显示中文错误提示、行号与定位按钮。
- [ ] 测试附加数据文件、图标与版本信息（Windows 文件属性中可见）。
- [ ] 测试移动端宽度（390px）无横向滚动、按钮可点击。
- [ ] 确认 `ALLOWED_ORIGINS` 只包含实际前端来源，`TRUST_PROXY` 仅在有可信代理时开启。
- [ ] 确认 `WORK_ROOT` 所在磁盘有足够空间，定时清理正常（任务过期后目录消失）。

---

## 7. 运维与故障排查

| 现象 | 排查方向 |
| --- | --- |
| 前端显示“无法连接转换服务” | 后端是否启动；`/api/health` 是否可访问；HTTPS 证书是否有效；`ALLOWED_ORIGINS` 是否包含前端 Origin；防火墙/安全组是否放行 443 |
| 浏览器报 CORS 错误 | `ALLOWED_ORIGINS` 必须写 Origin（协议 + 域名 + 端口），不能带路径或末尾 `/`；修改后需重启后端 |
| 状态显示“节点受限” | `/api/health` 的 `platform` 不是 `windows`，或 `pyinstaller_ready=false`；在 Windows 上安装依赖并重启 |
| 转换一直排队 | 有长任务占用唯一构建线程；查看 `/api/health` 的 `stats`；必要时提升 `MAX_CONCURRENT_BUILDS`（注意 CPU/内存） |
| SSE 进度不实时、最后一次性出现 | 反向代理缓冲了响应；Caddy 使用 `flush_interval -1`，Nginx 使用 `proxy_buffering off` |
| 依赖安装失败但包名正确 | 构建节点无法访问 PyPI/镜像、磁盘满、Python 版本无对应 wheel；查看任务日志中 `[pip]` 行 |
| 打包超时或产物过大 | 大型库（torch/tensorflow）导致；改用文件夹模式，提升超时/产物上限，或使用更高配置节点 |
| 磁盘持续增长 | 检查 `WORK_ROOT` 是否可写、清理线程是否正常运行；重启后端会清空上次残留目录；检查 `JOB_TTL_SECONDS` |
| 限流把所有用户当成同一 IP | 反向代理后未开启 `TRUST_PROXY=true`，所有请求来源都是 127.0.0.1；在确认仅本机代理访问后开启 |
| 打包 tkinter 程序失败 | 安装 Python 时未勾选 tcl/tk；重新安装 Python 或修复安装并勾选 tcl/tk and IDLE |

### 升级

```powershell
cd C:\apps\online-py2exe
git pull
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
# 重启 NSSM 服务
nssm restart Py2EXEBackend
```

升级会清空正在运行的任务（任务状态在内存中），建议在低峰期操作。

### 扩容说明

- 单个后端实例使用**内存任务队列**与**本地磁盘产物**，请保持单进程运行（不要给 uvicorn 加多 worker）。
- 提高吞吐优先调整 `MAX_CONCURRENT_BUILDS`（例如 2），并确保磁盘与内存充足。
- 如需多节点，需在前端/负载均衡层做会话保持（同一任务的状态查询与下载必须落到同一节点），或自行引入共享存储与队列；本项目默认不包含分布式调度。
- 本项目不提供 Linux → Windows 的交叉编译镜像；请使用 Windows 节点。

---

## 8. 回滚

- 前端：在 GitHub 仓库 Actions 中重新运行历史成功的 Pages 部署，或 `git revert` 后推送。
- 后端：`git checkout <上一个稳定提交>` → 重装依赖（如变更）→ 重启服务。
- 任务与产物均为临时数据，回滚无需迁移数据库。
