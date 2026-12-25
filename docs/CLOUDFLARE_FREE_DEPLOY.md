# 免费永久部署：Cloudflare Pages Functions + GitHub Actions

当前线上站点 <https://githug3x.github.io/onlinepy2exe-tool/> 使用本方案，不需要自备服务器，也不依赖个人电脑开机。

## 1. 为什么不能只用 Cloudflare 直接打包

- Cloudflare Workers / Pages Functions 运行在 Linux 边缘 V8 隔离环境中，不能执行 PyInstaller 或原生 Windows 进程，也无法生成 Windows PE `.exe`。
- Cloudflare Containers 是 Linux 容器且需要付费计划，同样不能原生交叉编译 Windows 可执行文件。
- 因此本方案把 Cloudflare 用作**免费控制面**，把真正的 Windows 打包交给 **GitHub Actions 的免费 Windows Runner**。

## 2. 架构

```text
GitHub Pages (frontend/)
        │  HTTPS + JSON / SSE
        ▼
Cloudflare Pages Functions  https://onlinepy2exe-api.pages.dev
  ├─ 参数/大小校验、每 IP 限流
  ├─ 任务状态与日志（Cloudflare D1）
  ├─ 输入代码/图标/数据暂存（Cloudflare KV）
  ├─ workflow_dispatch 触发 GitHub Actions
  └─ /api/jobs/{id}/download 代理下载并清理过期任务
        │
        ▼
GitHub Actions (windows-latest)
  ├─ build job：拉取输入 → backend/app 校验/依赖安装/PyInstaller 打包
  ├─ 上传构建产物 artifact
  └─ publish job：创建临时 GitHub Release 资产并回调 Worker 完成
```

安全设计：

- `build` 作业不持有仓库写权限，`GITHUB_TOKEN` 仅存在于可信的 `publish` 作业；构建脚本在启动子进程前清除 `CALLBACK_SECRET` 和 Actions 运行时令牌。
- 用户代码只做 AST 静态分析，不执行；第三方依赖在一次性 GitHub Runner 上安装，不触碰你的电脑。
- 每个任务产物以 `py2exe-<job_id>` 临时 Release 保存，默认 30 分钟过期，由 Worker 定时/健康检查懒清理删除 Release、Tag、D1 记录与 KV 输入。
- 前端只允许来自 `https://githug3x.github.io` 的跨域请求。

## 3. 已创建的资源

| 资源 | 名称 / 地址 |
| --- | --- |
| 前端 | GitHub Pages：<https://githug3x.github.io/onlinepy2exe-tool/> |
| 仓库 | `Githug3x/onlinepy2exe-tool` |
| API 项目 | Cloudflare Pages 项目 `onlinepy2exe-api`，生产地址 <https://onlinepy2exe-api.pages.dev> |
| Worker | `onlinepy2exe-api.githug3x.workers.dev`（与 Pages 共用同一份 `worker/src/index.js`；部分网络可能无法解析 `workers.dev`，前端使用 `pages.dev` 地址） |
| D1 数据库 | `py2exe-db`（表结构见 `worker/schema.sql`） |
| KV 命名空间 | 绑定名 `INPUT` |
| Actions 变量 | `WORKER_URL=https://onlinepy2exe-api.pages.dev` |
| Actions Secret | `CALLBACK_SECRET` |
| Pages / Worker Secret | `CALLBACK_SECRET`、`GH_TOKEN`（触发 workflow_dispatch、清理 Release） |

> 注意：当前 Worker/Pages 配置中的 `GH_REPO` 使用 `Githug3x/onlinepy2exe-tool`（首字母大写）。某些认证 API 请求对大小写敏感，修改时请保持不变。

## 4. 部署 / 更新步骤

前置工具：Node.js（Wrangler 4.80.0 支持 Node 22.14）、Python、`gh` CLI、Wrangler 登录（`npx wrangler@4.80.0 login`）。

```powershell
cd online-py2exe

# 1) 初始化/更新 D1 表结构（首次或 schema.sql 变更时）
cd worker
npx wrangler@4.80.0 d1 execute py2exe-db --file=schema.sql --remote

# 2) 部署 Worker（可选，Pages 使用同一份代码）
npx wrangler@4.80.0 deploy

# 3) 部署 Pages Functions API
cd ..\pages-api
npx wrangler@4.80.0 pages deploy public --project-name onlinepy2exe-api --branch main --commit-dirty=true
cd ..

# 4) 发布前端（GitHub Pages）
powershell -ExecutionPolicy Bypass -File scripts\deploy-pages.ps1
```

首次配置 Secrets（不要提交到仓库）：

```powershell
# 生成回调密钥
$secret = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')

# Pages 项目 Secrets（需先设置 CLOUDFLARE_API_TOKEN 或交互登录）
$secret | npx wrangler@4.80.0 pages secret put CALLBACK_SECRET --project-name onlinepy2exe-api
gh auth token | npx wrangler@4.80.0 pages secret put GH_TOKEN --project-name onlinepy2exe-api

# Worker Secrets（如果使用 Worker 地址）
$secret | npx wrangler@4.80.0 secret put CALLBACK_SECRET
gh auth token | npx wrangler@4.80.0 secret put GH_TOKEN

# GitHub 仓库变量与 Secret
gh variable set WORKER_URL --repo Githug3x/onlinepy2exe-tool --body "https://onlinepy2exe-api.pages.dev"
$secret | gh secret set CALLBACK_SECRET --repo Githug3x/onlinepy2exe-tool
```

前端 API 地址在 `frontend/config.js` 的 `apiBase` 中设置；修改后重新发布 `gh-pages` 即可。

`GH_TOKEN` 当前使用 `gh` CLI 的 OAuth 令牌（`repo` + `workflow` 权限）。如需更小权限，建议改为仅授权本仓库的 Fine-grained PAT：`Actions: Read and write`、`Contents: Read and write`、`Metadata: Read`。

## 5. 免费额度与限制

Cloudflare 免费额度（以官方当前政策为准）：

- Workers / Pages Functions：约 100,000 请求/天，单请求 10 ms CPU；D1 免费 5 GB 存储、约 100,000 写/天；KV 免费 1 GB 存储、约 1,000 写/天（每个任务至少 1 次输入写入）。
- GitHub Actions：公共仓库标准 Windows Runner 免费；构建流程已精简（仅安装 `pyinstaller` + `pydantic` 并缓存到 `.py-build-deps`、不执行 checkout、Publish 作业不重复安装 Python），命中依赖缓存时简单任务约 **35–50 秒**（其中 PyInstaller 构建约 9–12 秒）；首次冷缓存或 GitHub Runner 繁忙时可能 50–80 秒。
- 产物保留 30 分钟；每 IP 10 分钟最多 10 个任务、最多 2 个活跃任务；全局最多 8 个活跃任务、同时 1 个 Runner 构建。
- 代码上限 256 KB，附加数据最多 8 个/合计 6 MB，图标 512 KB，请求体 12 MB。
- 临时 Release 资产在过期前是公开可下载的（URL 不易猜测，但会出现在公共仓库 Releases 列表中），过期后由 Worker 清理。
- 通过 GitHub Actions 构建任意公开提交的代码可能受 GitHub 合理使用政策约束；如果访问量增大，建议增加人机验证、登录或更严格限流。

## 6. 常见问题

- **任务一直 queued**：检查 `.github/workflows/build.yml` 是否存在于 `main`；检查仓库变量 `WORKER_URL` 是否正确；检查 `GH_TOKEN` 是否有 `Actions: write` 与 `Contents: write`；在 GitHub 仓库 Actions 页面查看是否成功触发。
- **健康检查显示服务在线但转换失败**：查看任务日志中的 `[worker]`、`[pip]`、`[pyinstaller]` 行，或打开 GitHub Actions 对应运行记录。
- **下载 404/410**：产物已超过 30 分钟 TTL 被清理，重新提交即可。
- **`workers.dev` 打不开**：部分地区 DNS 可能污染 `*.workers.dev`；请使用 `https://onlinepy2exe-api.pages.dev`（前端当前即使用该地址）。
- **域名 `onlinepy2exe-tool.github.io`**：仍需拥有 `onlinepy2exe-tool` 这个 GitHub 账号/组织并创建同名仓库；Cloudflare Pages 自定义域名则需要一个托管到 Cloudflare 的自有域名。
