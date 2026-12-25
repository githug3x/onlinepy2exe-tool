/**
 * Py2EXE Online control plane (Cloudflare Worker, free plan friendly).
 *
 * The Worker only handles API validation, rate limiting, job state (D1),
 * input staging (KV) and SSE progress. Real Windows builds run on GitHub
 * Actions' free Windows runners; the resulting .exe/.zip is published as a
 * short-lived GitHub Release asset.
 */

const JSON_TYPE = "application/json; charset=utf-8";
const MAX_LOGS_PER_CALL = 100;
const MAX_LOG_LENGTH = 600;

class HttpError extends Error {
  constructor(status, code, message, hint = "", extra = {}) {
    super(message);
    this.status = status;
    this.code = code;
    this.hint = hint;
    this.extra = extra;
  }
}

function nowSec() {
  return Date.now() / 1000;
}

function intVar(env, name, fallback) {
  const value = Number.parseInt(env[name], 10);
  return Number.isFinite(value) ? value : fallback;
}

function newJobId() {
  return crypto.randomUUID().replace(/-/g, "");
}

function corsHeaders(request, env) {
  const origin = request.headers.get("Origin") || "";
  const allowed = String(env.ALLOWED_ORIGINS || "")
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
  const headers = {
    "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Last-Event-ID, Accept",
    "Access-Control-Expose-Headers": "Content-Disposition",
    "Access-Control-Max-Age": "86400",
    Vary: "Origin",
  };
  if (allowed.includes("*")) {
    headers["Access-Control-Allow-Origin"] = "*";
  } else if (origin && allowed.includes(origin)) {
    headers["Access-Control-Allow-Origin"] = origin;
  }
  return headers;
}

function jsonResponse(data, status, request, env, extraHeaders = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": JSON_TYPE,
      "Cache-Control": "no-store",
      ...corsHeaders(request, env),
      ...extraHeaders,
    },
  });
}

function errorResponse(request, env, status, code, message, hint = "", extra = {}) {
  return jsonResponse({ error: { code, message, hint, ...extra } }, status, request, env);
}

function errorFromException(request, env, exc) {
  if (exc instanceof HttpError) {
    return errorResponse(request, env, exc.status, exc.code, exc.message, exc.hint, exc.extra);
  }
  console.error("unhandled worker error", exc && exc.stack ? exc.stack : exc);
  return errorResponse(
    request,
    env,
    500,
    "INTERNAL_ERROR",
    "转换服务内部错误",
    "请稍后重试；若问题持续出现，请检查 Worker 日志。",
  );
}

function parseJson(value, fallback = null) {
  if (!value) return fallback;
  try {
    return JSON.parse(value);
  } catch (_err) {
    return fallback;
  }
}

function truncate(text, maxLen) {
  const value = String(text == null ? "" : text);
  return value.length > maxLen ? value.slice(0, maxLen) : value;
}

function cleanSourceName(raw) {
  let name = String(raw || "").replace(/\\/g, "/").split("/").pop() || "";
  name = name.replace(/[\u0000-\u001f\u007f]/g, "").trim();
  if (!name) return "main.py";
  if (!/\.(py|pyw)$/i.test(name)) {
    throw new HttpError(400, "UNSUPPORTED_FILE", "仅支持 .py 或 .pyw 源文件", "请上传 Python 源代码文件，或将代码粘贴到编辑器中。");
  }
  if (name.length > 120) {
    const dot = name.lastIndexOf(".");
    name = name.slice(0, 110) + name.slice(dot);
  }
  return name;
}

function cleanExeName(raw, fallback) {
  let value = String(raw || "").trim();
  if (value.toLowerCase().endsWith(".exe")) value = value.slice(0, -4);
  value = value.replace(/[<>:"/\\|?*\u0000-\u001f]/g, "").replace(/^\.+/, "").replace(/[. ]+$/, "");
  value = value.slice(0, 60);
  if (!value) value = fallback || "app";
  return value;
}

function cleanDataPath(raw) {
  let value = String(raw || "").replace(/\\/g, "/").trim();
  value = value.replace(/^\.?\//, "");
  if (!value || value.startsWith("/") || /^[a-zA-Z]:/.test(value)) {
    throw new HttpError(400, "INVALID_OPTIONS", `附加数据目标路径无效：${raw || ""}`, "目标路径必须是相对路径，例如 config.json 或 assets/logo.png。");
  }
  const parts = value.split("/");
  if (parts.some((part) => !part || part === "." || part === ".." || /[<>:"|?*\u0000-\u001f]/.test(part))) {
    throw new HttpError(400, "INVALID_OPTIONS", `附加数据目标路径无效：${raw || ""}`, "目标路径必须是相对路径，且不能包含 .. 或非法字符。");
  }
  if (value.length > 200) {
    throw new HttpError(400, "INVALID_OPTIONS", "附加数据目标路径过长", "请缩短目标路径后重试。");
  }
  return value;
}

function isFileLike(value) {
  return Boolean(value) && typeof value === "object" && typeof value.arrayBuffer === "function" && typeof value.name === "string";
}

function decodeSourceBytes(buffer) {
  const bytes = new Uint8Array(buffer);
  if (bytes.includes(0)) {
    throw new HttpError(400, "INVALID_INPUT", "文件内容不是文本格式的 Python 源码", "请确认上传的是 .py 文件，而不是二进制文件或压缩包。");
  }
  for (const encoding of ["utf-8", "gb18030"]) {
    try {
      const text = new TextDecoder(encoding).decode(bytes);
      return text.replace(/^\uFEFF/, "");
    } catch (_err) {
      // try next encoding
    }
  }
  throw new HttpError(400, "INVALID_INPUT", "无法识别源代码文件的文本编码", "请将文件另存为 UTF-8 编码后重新上传。");
}

function encodeBase64(bytes) {
  // Only used by tests/health? Kept out of request path; binary inputs are stored in KV directly.
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  return btoa(binary);
}

async function getJob(env, jobId) {
  return env.DB.prepare("SELECT * FROM jobs WHERE id = ?").bind(jobId).first();
}

async function getLogs(env, jobId, limit = 120) {
  const { results } = await env.DB.prepare(
    "SELECT payload FROM events WHERE job_id = ? AND type = 'log' ORDER BY seq DESC LIMIT ?",
  )
    .bind(jobId, limit)
    .all();
  return (results || [])
    .reverse()
    .map((row) => parseJson(row.payload, {}).message || "")
    .filter(Boolean);
}

async function snapshot(env, job, includeLogs = true) {
  const logs = includeLogs ? await getLogs(env, job.id) : [];
  return {
    job_id: job.id,
    status: job.status,
    stage: job.stage,
    progress: job.progress,
    message: job.message,
    level: job.level,
    queue_position: 0,
    source_name: job.source_name,
    exe_name: job.exe_name,
    created_at: job.created_at,
    started_at: job.started_at,
    finished_at: job.finished_at,
    expires_at: job.expires_at,
    error: parseJson(job.error_json, null),
    result: parseJson(job.result_json, null),
    logs,
  };
}

async function dispatchWorkflow(env, jobId) {
  if (!env.GH_TOKEN) {
    throw new HttpError(503, "SERVER_BUSY", "构建服务尚未完成配置", "Worker 缺少 GH_TOKEN 密钥，请管理员检查部署配置。");
  }
  const url = `https://api.github.com/repos/${env.GH_REPO}/actions/workflows/${env.GH_WORKFLOW}/dispatches`;
  const response = await fetch(url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.GH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "onlinepy2exe-worker",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ ref: env.GH_REF || "main", inputs: { job_id: jobId } }),
  });
  if (response.status !== 204) {
    const detail = truncate(await response.text(), 500);
    throw new HttpError(503, "SERVER_BUSY", "构建队列暂时不可用", "请稍后重试；若问题持续出现，请检查 GitHub Actions 配置。", {
      detail: `GitHub dispatch failed: HTTP ${response.status} ${detail}`,
    });
  }
}

async function deleteRelease(env, tag) {
  if (!tag || !env.GH_TOKEN) return;
  try {
    const headers = {
      Authorization: `Bearer ${env.GH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "onlinepy2exe-worker",
    };
    const releaseResp = await fetch(`https://api.github.com/repos/${env.GH_REPO}/releases/tags/${encodeURIComponent(tag)}`, { headers });
    if (releaseResp.ok) {
      const release = await releaseResp.json();
      await fetch(`https://api.github.com/repos/${env.GH_REPO}/releases/${release.id}`, { method: "DELETE", headers });
    }
    await fetch(`https://api.github.com/repos/${env.GH_REPO}/git/refs/tags/${encodeURIComponent(tag)}`, { method: "DELETE", headers });
  } catch (err) {
    console.error("delete release failed", tag, err && err.message ? err.message : err);
  }
}

async function deleteJobRows(env, job) {
  await env.DB.batch([
    env.DB.prepare("DELETE FROM events WHERE job_id = ?").bind(job.id),
    env.DB.prepare("DELETE FROM jobs WHERE id = ?").bind(job.id),
  ]);
  try {
    await env.INPUT.delete(`input:${job.id}`);
    await env.INPUT.delete(`icon:${job.id}`);
    for (let i = 0; i < 8; i += 1) await env.INPUT.delete(`data:${job.id}:${i}`);
  } catch (err) {
    console.error("kv cleanup failed", job.id, err && err.message ? err.message : err);
  }
}

async function handleHealth(request, env) {
  let stats = { total: 0, running: 0, queued: 0 };
  try {
    const row = await env.DB.prepare(
      "SELECT COUNT(*) AS total, SUM(CASE WHEN status = 'running' THEN 1 ELSE 0 END) AS running, SUM(CASE WHEN status = 'queued' THEN 1 ELSE 0 END) AS queued FROM jobs",
    ).first();
    stats = {
      total: Number(row && row.total) || 0,
      running: Number(row && row.running) || 0,
      queued: Number(row && row.queued) || 0,
    };
  } catch (err) {
    console.error("health stats failed", err && err.message ? err.message : err);
  }
  return jsonResponse(
    {
      status: "ok",
      service: "Py2EXE Online",
      version: "1.0.0",
      platform: "windows",
      platform_label: "Windows",
      python_version: "3.12",
      pyinstaller_version: "6.22.3",
      pyinstaller_ready: true,
      backend: "cloudflare-worker+github-actions",
      limits: {
        max_code_bytes: intVar(env, "MAX_CODE_BYTES", 262144),
        max_data_files: intVar(env, "MAX_DATA_FILES", 8),
        max_data_file_bytes: intVar(env, "MAX_DATA_FILE_BYTES", 2097152),
        max_data_total_bytes: intVar(env, "MAX_DATA_TOTAL_BYTES", 6291456),
        max_icon_bytes: intVar(env, "MAX_ICON_BYTES", 524288),
        max_artifact_bytes: 536870912,
        max_dependencies: 20,
        max_extra_packages: 10,
        max_hidden_imports: 30,
        max_collect_all: 15,
        job_ttl_seconds: intVar(env, "JOB_TTL_SECONDS", 1800),
        max_active_jobs_per_ip: intVar(env, "MAX_ACTIVE_JOBS_PER_IP", 2),
        max_concurrent_builds: intVar(env, "MAX_GLOBAL_ACTIVE", 8),
        build_timeout_seconds: 600,
        rate_limit_jobs: intVar(env, "RATE_LIMIT_JOBS", 10),
      },
      stats,
      time: nowSec(),
    },
    200,
    request,
    env,
  );
}

async function handleSubmit(request, env) {
  const maxRequestBytes = intVar(env, "MAX_REQUEST_BYTES", 12 * 1024 * 1024);
  const contentLength = Number.parseInt(request.headers.get("Content-Length") || "0", 10);
  if (Number.isFinite(contentLength) && contentLength > maxRequestBytes) {
    throw new HttpError(413, "PAYLOAD_TOO_LARGE", "提交内容超过大小上限", "请减少代码、图标或附加数据的大小后重试。");
  }

  let form;
  try {
    form = await request.formData();
  } catch (_err) {
    throw new HttpError(400, "INVALID_INPUT", "无法解析提交的表单数据", "请刷新页面后重新提交。");
  }

  const maxCodeBytes = intVar(env, "MAX_CODE_BYTES", 262144);
  const maxIconBytes = intVar(env, "MAX_ICON_BYTES", 524288);
  const maxDataFiles = intVar(env, "MAX_DATA_FILES", 8);
  const maxDataFileBytes = intVar(env, "MAX_DATA_FILE_BYTES", 2097152);
  const maxDataTotalBytes = intVar(env, "MAX_DATA_TOTAL_BYTES", 6291456);

  // 1. Source code: uploaded file wins over pasted text.
  const sourceFile = form.get("source_file");
  let codeText;
  let sourceName;
  if (isFileLike(sourceFile) && sourceFile.name) {
    sourceName = cleanSourceName(sourceFile.name);
    const buffer = await sourceFile.arrayBuffer();
    if (buffer.byteLength > maxCodeBytes) {
      throw new HttpError(413, "CODE_TOO_LARGE", `源代码文件超过大小上限（${Math.floor(maxCodeBytes / 1024)} KB）`, "请精简代码或将项目拆分为多个脚本后分次转换。");
    }
    codeText = decodeSourceBytes(buffer);
  } else {
    const codeField = form.get("code");
    if (typeof codeField !== "string" || !codeField.trim()) {
      throw new HttpError(400, "INVALID_INPUT", "请提供 Python 代码", "在编辑器中粘贴代码，或上传 .py / .pyw 文件。");
    }
    codeText = codeField;
    sourceName = form.get("filename") ? cleanSourceName(form.get("filename")) : "main.py";
  }
  if (new TextEncoder().encode(codeText).byteLength > maxCodeBytes) {
    throw new HttpError(413, "CODE_TOO_LARGE", `代码大小超过上限（${Math.floor(maxCodeBytes / 1024)} KB）`, "请精简代码或拆分项目后分次转换。");
  }

  // 2. Options.
  let options = {};
  const optionsField = form.get("options");
  if (typeof optionsField === "string" && optionsField.trim()) {
    try {
      options = JSON.parse(optionsField);
    } catch (err) {
      throw new HttpError(400, "INVALID_OPTIONS", "构建选项不是有效的 JSON", "请刷新页面后重新填写构建选项。", { detail: String(err && err.message ? err.message : err) });
    }
  }
  if (!options || typeof options !== "object" || Array.isArray(options)) {
    throw new HttpError(400, "INVALID_OPTIONS", "构建选项必须是一个 JSON 对象");
  }
  if (JSON.stringify(options).length > 64 * 1024) {
    throw new HttpError(400, "INVALID_OPTIONS", "构建选项内容过大");
  }
  const fallbackExe = sourceName.replace(/\.(py|pyw)$/i, "") || "app";
  const exeName = cleanExeName(options.exe_name, fallbackExe);
  options.exe_name = exeName;

  // 3. Icon.
  let iconFile = null;
  const iconField = form.get("icon");
  if (isFileLike(iconField) && iconField.name) {
    const buffer = await iconField.arrayBuffer();
    if (buffer.byteLength > maxIconBytes) {
      throw new HttpError(413, "ICON_TOO_LARGE", `图标文件超过大小上限（${Math.floor(maxIconBytes / 1024)} KB）`, "请压缩图标文件后重试。");
    }
    if (buffer.byteLength < 6 || !/\.ico$/i.test(iconField.name)) {
      throw new HttpError(400, "INVALID_ICON", "图标文件格式无效", "请选择标准的 Windows .ico 图标文件。");
    }
    const head = new Uint8Array(buffer, 0, 4);
    if (head[0] !== 0 || head[1] !== 0 || head[2] !== 1 || head[3] !== 0) {
      throw new HttpError(400, "INVALID_ICON", "图标文件格式无效", "请选择标准的 Windows .ico 图标文件。");
    }
    iconFile = { name: truncate(iconField.name, 100), buffer };
  }

  // 4. Extra data files.
  const rawDataFiles = form.getAll("data_files").filter((item) => isFileLike(item) && item.name);
  if (rawDataFiles.length > maxDataFiles) {
    throw new HttpError(400, "INVALID_OPTIONS", `附加数据文件最多 ${maxDataFiles} 个`, "请减少附加文件数量后重试。");
  }
  let targetPaths = [];
  const dataPathsField = form.get("data_paths");
  if (typeof dataPathsField === "string" && dataPathsField.trim()) {
    try {
      const parsed = JSON.parse(dataPathsField);
      if (!Array.isArray(parsed) || !parsed.every((item) => typeof item === "string")) {
        throw new Error("not a string array");
      }
      targetPaths = parsed;
    } catch (_err) {
      throw new HttpError(400, "INVALID_OPTIONS", "附加数据路径参数格式无效");
    }
  }
  if (targetPaths.length && targetPaths.length !== rawDataFiles.length) {
    throw new HttpError(400, "INVALID_OPTIONS", "附加数据文件与目标路径数量不一致");
  }
  const dataFiles = [];
  const seenTargets = new Set();
  let totalData = 0;
  for (let index = 0; index < rawDataFiles.length; index += 1) {
    const file = rawDataFiles[index];
    const rawName = String(file.name || `file-${index + 1}`).replace(/\\/g, "/").split("/").pop();
    const target = cleanDataPath(index < targetPaths.length ? targetPaths[index] : rawName);
    if (seenTargets.has(target)) {
      throw new HttpError(400, "INVALID_OPTIONS", `附加数据目标路径重复：${target}`);
    }
    seenTargets.add(target);
    const buffer = await file.arrayBuffer();
    if (buffer.byteLength > maxDataFileBytes) {
      throw new HttpError(413, "DATA_FILE_TOO_LARGE", `附加数据文件 ${rawName} 超过单文件上限（${Math.floor(maxDataFileBytes / 1024)} KB）`, "请压缩或拆分数据文件后重试。");
    }
    totalData += buffer.byteLength;
    if (totalData > maxDataTotalBytes) {
      throw new HttpError(413, "DATA_FILE_TOO_LARGE", `附加数据文件总大小超过上限（${Math.floor(maxDataTotalBytes / 1024 / 1024)} MB）`, "请减少附加数据文件后重试。");
    }
    dataFiles.push({ filename: truncate(rawName, 120), target_path: target, size: buffer.byteLength, buffer });
  }

  // 5. Rate limits / active jobs.
  const ip = request.headers.get("CF-Connecting-IP") || "unknown";
  const now = nowSec();
  const windowSec = intVar(env, "RATE_LIMIT_WINDOW_SECONDS", 600);
  const rateLimit = intVar(env, "RATE_LIMIT_JOBS", 10);
  const maxActivePerIp = intVar(env, "MAX_ACTIVE_JOBS_PER_IP", 2);
  const maxGlobalActive = intVar(env, "MAX_GLOBAL_ACTIVE", 8);

  const recent = await env.DB.prepare("SELECT COUNT(*) AS count FROM jobs WHERE ip = ? AND created_at > ?").bind(ip, now - windowSec).first();
  if ((Number(recent && recent.count) || 0) >= rateLimit) {
    throw new HttpError(429, "RATE_LIMITED", "提交过于频繁", `每 ${Math.max(1, Math.round(windowSec / 60))} 分钟最多提交 ${rateLimit} 个任务，请稍后再试。`);
  }
  const activeIp = await env.DB.prepare("SELECT COUNT(*) AS count FROM jobs WHERE ip = ? AND status IN ('queued', 'running')").bind(ip).first();
  if ((Number(activeIp && activeIp.count) || 0) >= maxActivePerIp) {
    throw new HttpError(429, "TOO_MANY_ACTIVE_JOBS", "已有任务正在进行", "请等待当前任务完成后再提交新任务。");
  }
  const activeGlobal = await env.DB.prepare("SELECT COUNT(*) AS count FROM jobs WHERE status IN ('queued', 'running')").first();
  if ((Number(activeGlobal && activeGlobal.count) || 0) >= maxGlobalActive) {
    throw new HttpError(429, "SERVER_BUSY", "当前构建队列繁忙", "请稍后重试。");
  }

  // 6. Persist input to KV, job row to D1, then dispatch Actions.
  const jobId = newJobId();
  const input = {
    job_id: jobId,
    code: codeText,
    source_name: sourceName,
    options,
    icon_name: iconFile ? iconFile.name : "",
    data_files: dataFiles.map((item) => ({ filename: item.filename, target_path: item.target_path, size: item.size })),
  };
  const ttl = Math.max(3600, intVar(env, "JOB_TTL_SECONDS", 1800) + 1800);
  await env.INPUT.put(`input:${jobId}`, JSON.stringify(input), { expirationTtl: ttl });
  if (iconFile) {
    await env.INPUT.put(`icon:${jobId}`, iconFile.buffer, { expirationTtl: ttl });
  }
  for (let index = 0; index < dataFiles.length; index += 1) {
    await env.INPUT.put(`data:${jobId}:${index}`, dataFiles[index].buffer, { expirationTtl: ttl });
  }

  await env.DB.prepare(
    "INSERT INTO jobs (id, status, stage, progress, message, level, source_name, exe_name, ip, created_at) VALUES (?, 'queued', 'queued', 0, ?, 'info', ?, ?, ?, ?)",
  )
    .bind(jobId, "任务已进入队列，等待 Windows 构建节点启动…", sourceName, exeName, ip, now)
    .run();

  try {
    await dispatchWorkflow(env, jobId);
  } catch (err) {
    await deleteJobRows(env, { id: jobId });
    throw err;
  }

  return jsonResponse(
    {
      job_id: jobId,
      status: "queued",
      stream_url: `/api/jobs/${jobId}/events`,
      status_url: `/api/jobs/${jobId}`,
    },
    202,
    request,
    env,
  );
}

async function requireJob(env, jobId) {
  const job = await getJob(env, jobId);
  if (!job) {
    throw new HttpError(404, "JOB_NOT_FOUND", "任务不存在或已过期", "构建产物仅保留有限时间，请重新提交转换任务。");
  }
  if (job.expires_at && job.expires_at <= nowSec()) {
    await deleteRelease(env, job.release_tag);
    await deleteJobRows(env, job);
    throw new HttpError(404, "JOB_NOT_FOUND", "任务不存在或已过期", "构建产物仅保留有限时间，请重新提交转换任务。");
  }
  return job;
}

async function handleSnapshot(request, env, jobId) {
  const job = await requireJob(env, jobId);
  return jsonResponse(await snapshot(env, job), 200, request, env);
}

async function handleDelete(request, env, jobId) {
  const job = await getJob(env, jobId);
  if (!job) {
    throw new HttpError(404, "JOB_NOT_FOUND", "任务不存在或已过期");
  }
  if (job.status === "queued" || job.status === "running") {
    throw new HttpError(409, "JOB_ACTIVE", "任务仍在进行中，暂时无法删除", "请等待任务完成后再删除记录。");
  }
  if (job.release_tag) await deleteRelease(env, job.release_tag);
  await deleteJobRows(env, job);
  return new Response(null, { status: 204, headers: corsHeaders(request, env) });
}

async function handleEvents(request, env, ctx, jobId, url) {
  await requireJob(env, jobId);
  let cursor = Number.parseInt(url.searchParams.get("after") || "0", 10);
  if (!Number.isFinite(cursor) || cursor < 0) cursor = 0;
  const lastEventId = request.headers.get("Last-Event-ID");
  if (lastEventId && /^\d+$/.test(lastEventId.trim())) {
    cursor = Number.parseInt(lastEventId.trim(), 10);
  }

  const encoder = new TextEncoder();
  const { readable, writable } = new TransformStream();
  const writer = writable.getWriter();

  const pump = async () => {
    try {
      const deadline = Date.now() + 24000;
      let sentDone = false;
      let iteration = 0;
      while (Date.now() < deadline) {
        const { results } = await env.DB.prepare(
          "SELECT seq, type, payload, created_at FROM events WHERE job_id = ? AND seq > ? ORDER BY seq ASC LIMIT 100",
        )
          .bind(jobId, cursor)
          .all();
        for (const row of results || []) {
          cursor = row.seq;
          const payload = parseJson(row.payload, {});
          const event = { seq: row.seq, type: row.type, timestamp: row.created_at, ...payload };
          await writer.write(encoder.encode(`id: ${row.seq}\nevent: ${row.type}\ndata: ${JSON.stringify(event)}\n\n`));
          if (row.type === "done") {
            sentDone = true;
            await writer.close();
            return;
          }
        }
        const current = await getJob(env, jobId);
        if (!current) {
          await writer.close();
          return;
        }
        if (current.status === "succeeded" || current.status === "failed") {
          if (!sentDone) {
            const payload =
              current.status === "succeeded"
                ? { status: "succeeded", result: parseJson(current.result_json, null) }
                : { status: "failed", error: parseJson(current.error_json, { code: "BUILD_FAILED", message: "构建失败", hint: "请查看构建日志了解详情。" }) };
            const event = { seq: cursor + 1, type: "done", timestamp: nowSec(), ...payload };
            await writer.write(encoder.encode(`id: ${event.seq}\nevent: done\ndata: ${JSON.stringify(event)}\n\n`));
          }
          await writer.close();
          return;
        }
        iteration += 1;
        if (iteration % 5 === 0) {
          await writer.write(encoder.encode(": ping\n\n"));
        }
        await new Promise((resolve) => setTimeout(resolve, 1500));
      }
      await writer.close();
    } catch (err) {
      console.error("sse pump error", err && err.message ? err.message : err);
      try {
        await writer.close();
      } catch (_err) {
        // already closed
      }
    }
  };
  ctx.waitUntil(pump());

  return new Response(readable, {
    status: 200,
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "no-cache, no-transform",
      "X-Accel-Buffering": "no",
      ...corsHeaders(request, env),
    },
  });
}

async function handleDownload(request, env, jobId) {
  const job = await requireJob(env, jobId);
  if (job.status === "failed") {
    throw new HttpError(409, "JOB_FAILED", "任务构建失败，没有可下载的产物");
  }
  if (job.status !== "succeeded") {
    throw new HttpError(409, "JOB_NOT_READY", "任务尚未完成，暂时无法下载", "请等待转换完成后再试。");
  }
  const result = parseJson(job.result_json, null);
  if (!result || !job.release_tag) {
    throw new HttpError(410, "ARTIFACT_EXPIRED", "下载文件已被清理", "请重新提交转换任务。");
  }
  if (job.expires_at && job.expires_at <= nowSec()) {
    await deleteRelease(env, job.release_tag);
    await deleteJobRows(env, job);
    throw new HttpError(410, "ARTIFACT_EXPIRED", "下载文件已过期", "请重新提交转换任务。");
  }
  const assetUrl = `https://github.com/${env.GH_REPO}/releases/download/${encodeURIComponent(job.release_tag)}/${encodeURIComponent(result.filename)}`;
  // Proxy through Cloudflare so users do not need direct access to GitHub release CDN.
  let upstream;
  try {
    upstream = await fetch(assetUrl, {
      headers: { "User-Agent": "onlinepy2exe-worker" },
      redirect: "follow",
    });
  } catch (err) {
    console.error("download proxy fetch failed", err && err.message ? err.message : err);
    throw new HttpError(502, "ARTIFACT_UNAVAILABLE", "下载文件暂时不可用", "请稍后重试；若问题持续出现，请重新提交转换任务。");
  }
  if (!upstream.ok || !upstream.body) {
    throw new HttpError(502, "ARTIFACT_UNAVAILABLE", "下载文件暂时不可用", "请稍后重试；若问题持续出现，请重新提交转换任务。");
  }
  const headers = {
    "Content-Type": "application/octet-stream",
    "Content-Disposition": `attachment; filename="${result.filename}"`,
    "Cache-Control": "no-store",
    ...corsHeaders(request, env),
  };
  const contentLength = upstream.headers.get("content-length");
  if (contentLength) headers["Content-Length"] = contentLength;
  return new Response(upstream.body, { status: 200, headers });
}

function requireInternalAuth(request, env) {
  const expected = env.CALLBACK_SECRET;
  const provided = request.headers.get("X-Callback-Secret") || "";
  if (!expected || provided !== expected) {
    throw new HttpError(403, "FORBIDDEN", "内部接口认证失败");
  }
}

async function handleInternalInput(request, env, jobId) {
  requireInternalAuth(request, env);
  const raw = await env.INPUT.get(`input:${jobId}`, "text");
  if (!raw) throw new HttpError(404, "JOB_NOT_FOUND", "任务输入不存在或已过期");
  return new Response(raw, {
    status: 200,
    headers: { "Content-Type": JSON_TYPE, "Cache-Control": "no-store" },
  });
}

async function handleInternalAsset(request, env, jobId, index) {
  requireInternalAuth(request, env);
  const key = index === null ? `icon:${jobId}` : `data:${jobId}:${index}`;
  const buffer = await env.INPUT.get(key, "arrayBuffer");
  if (!buffer) throw new HttpError(404, "NOT_FOUND", "资源不存在或已过期");
  return new Response(buffer, {
    status: 200,
    headers: { "Content-Type": "application/octet-stream", "Cache-Control": "no-store" },
  });
}

async function handleInternalUpdate(request, env, jobId) {
  requireInternalAuth(request, env);
  const job = await getJob(env, jobId);
  if (!job) throw new HttpError(404, "JOB_NOT_FOUND", "任务不存在");
  if (job.status === "succeeded" || job.status === "failed") {
    return jsonResponse({ ok: true, ignored: true }, 200, request, env);
  }
  let body;
  try {
    body = await request.json();
  } catch (_err) {
    throw new HttpError(400, "INVALID_INPUT", "无效的更新数据");
  }
  const now = nowSec();
  let seq = job.seq;
  const events = [];
  const sets = [];
  const values = [];
  const ttl = intVar(env, "JOB_TTL_SECONDS", 1800);

  const setField = (field, value) => {
    sets.push(`${field} = ?`);
    values.push(value);
  };

  if (body.progress && typeof body.progress === "object") {
    const p = body.progress;
    const progress = Math.max(job.progress, Math.min(100, Math.max(0, Number.parseInt(p.progress, 10) || 0)));
    const stage = truncate(p.stage || job.stage || "running", 40);
    const message = truncate(p.message || "正在构建…", 300);
    const level = ["info", "success", "warning", "error"].includes(p.level) ? p.level : "info";
    setField("status", "running");
    setField("stage", stage);
    setField("progress", progress);
    setField("message", message);
    setField("level", level);
    if (!job.started_at) setField("started_at", now);
    seq += 1;
    events.push({ seq, type: "progress", payload: { stage, progress, message, level } });
  } else if (body.status === "running" && job.status === "queued") {
    setField("status", "running");
    if (!job.started_at) setField("started_at", now);
  }

  const logs = Array.isArray(body.logs) ? body.logs.slice(0, MAX_LOGS_PER_CALL) : [];
  for (const line of logs) {
    const message = truncate(String(line == null ? "" : line).trim(), MAX_LOG_LENGTH);
    if (!message) continue;
    seq += 1;
    events.push({ seq, type: "log", payload: { message, level: "log" } });
  }

  let failed = false;
  if (body.status === "failed" || body.error) {
    failed = true;
    const error = body.error && typeof body.error === "object" ? body.error : { code: "BUILD_FAILED", message: "构建失败", hint: "请查看构建日志了解详情。" };
    const message = truncate(error.message || "构建失败", 300);
    setField("status", "failed");
    setField("stage", "failed");
    setField("level", "error");
    setField("message", message);
    setField("error_json", JSON.stringify(error));
    setField("finished_at", now);
    setField("expires_at", now + ttl);
    seq += 1;
    events.push({ seq, type: "done", payload: { status: "failed", error } });
  }

  if (!sets.length && !events.length) {
    return jsonResponse({ ok: true }, 200, request, env);
  }
  setField("seq", seq);
  values.push(jobId);
  const statements = [env.DB.prepare(`UPDATE jobs SET ${sets.join(", ")} WHERE id = ?`).bind(...values)];
  for (const event of events) {
    statements.push(
      env.DB.prepare("INSERT OR REPLACE INTO events (job_id, seq, type, payload, created_at) VALUES (?, ?, ?, ?, ?)").bind(
        jobId,
        event.seq,
        event.type,
        JSON.stringify(event.payload),
        now,
      ),
    );
  }
  await env.DB.batch(statements);
  return jsonResponse({ ok: true, failed }, 200, request, env);
}

async function handleInternalComplete(request, env, jobId) {
  requireInternalAuth(request, env);
  const job = await getJob(env, jobId);
  if (!job) throw new HttpError(404, "JOB_NOT_FOUND", "任务不存在");
  if (job.status === "succeeded" || job.status === "failed") {
    return jsonResponse({ ok: true, ignored: true }, 200, request, env);
  }
  let body;
  try {
    body = await request.json();
  } catch (_err) {
    throw new HttpError(400, "INVALID_INPUT", "无效的完成数据");
  }
  if (!body.result || typeof body.result !== "object" || !body.release_tag) {
    throw new HttpError(400, "INVALID_INPUT", "缺少构建结果或发布标签");
  }
  const now = nowSec();
  const ttl = intVar(env, "JOB_TTL_SECONDS", 1800);
  const expiresAt = now + ttl;
  const result = {
    ...body.result,
    expires_at: expiresAt,
    download_url: `/api/jobs/${jobId}/download`,
  };
  const seq = job.seq + 1;
  const payload = { status: "succeeded", result };
  await env.DB.batch([
    env.DB.prepare(
      "UPDATE jobs SET status = 'succeeded', stage = 'done', progress = 100, level = 'success', message = ?, finished_at = ?, expires_at = ?, result_json = ?, release_tag = ?, seq = ? WHERE id = ?",
    ).bind("转换完成，可下载生成的文件", now, expiresAt, JSON.stringify(result), String(body.release_tag), seq, jobId),
    env.DB.prepare("INSERT OR REPLACE INTO events (job_id, seq, type, payload, created_at) VALUES (?, ?, 'done', ?, ?)").bind(
      jobId,
      seq,
      JSON.stringify(payload),
      now,
    ),
  ]);
  return jsonResponse({ ok: true }, 200, request, env);
}

async function handleCleanup(env) {
  const now = nowSec();
  const { results } = await env.DB.prepare(
    "SELECT * FROM jobs WHERE (expires_at IS NOT NULL AND expires_at <= ?) OR (created_at < ?) ORDER BY created_at ASC LIMIT 20",
  )
    .bind(now, now - 7200)
    .all();
  for (const job of results || []) {
    if (job.release_tag) await deleteRelease(env, job.release_tag);
    await deleteJobRows(env, job);
  }
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const path = url.pathname;
    try {
      if (request.method === "OPTIONS") {
        return new Response(null, { status: 204, headers: corsHeaders(request, env) });
      }
      if (path === "/api/health" && request.method === "GET") {
        // Pages Functions has no cron trigger; opportunistically clean up expired jobs on health checks.
        ctx.waitUntil(handleCleanup(env).catch((err) => console.error("cleanup failed", err && err.message ? err.message : err)));
        return await handleHealth(request, env);
      }
      if (path === "/api/libraries" && request.method === "GET") {
        return jsonResponse({ libraries: [] }, 200, request, env);
      }
      if (path === "/api/jobs" && request.method === "POST") {
        return await handleSubmit(request, env);
      }

      let match = path.match(/^\/api\/jobs\/([a-f0-9]{32})(?:\/(events|download))?$/);
      if (match) {
        const jobId = match[1];
        const action = match[2];
        if (action === "events" && request.method === "GET") {
          return await handleEvents(request, env, ctx, jobId, url);
        }
        if (action === "download" && request.method === "GET") {
          return await handleDownload(request, env, jobId);
        }
        if (!action && request.method === "GET") {
          return await handleSnapshot(request, env, jobId);
        }
        if (!action && request.method === "DELETE") {
          return await handleDelete(request, env, jobId);
        }
      }

      match = path.match(/^\/internal\/jobs\/([a-f0-9]{32})\/(input|icon|data\/(\d+)|update|complete)$/);
      if (match) {
        const jobId = match[1];
        const action = match[2];
        if (action === "input" && request.method === "GET") {
          return await handleInternalInput(request, env, jobId);
        }
        if (action === "icon" && request.method === "GET") {
          return await handleInternalAsset(request, env, jobId, null);
        }
        if (action.startsWith("data/") && request.method === "GET") {
          return await handleInternalAsset(request, env, jobId, Number.parseInt(match[3], 10));
        }
        if (action === "update" && request.method === "POST") {
          return await handleInternalUpdate(request, env, jobId);
        }
        if (action === "complete" && request.method === "POST") {
          return await handleInternalComplete(request, env, jobId);
        }
      }

      return errorResponse(request, env, 404, "NOT_FOUND", "接口不存在", "");
    } catch (exc) {
      return errorFromException(request, env, exc);
    }
  },

  async scheduled(_event, env, ctx) {
    ctx.waitUntil(handleCleanup(env));
  },
};
