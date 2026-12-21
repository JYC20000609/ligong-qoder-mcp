"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");

const CONTEXT_WINDOW_TOKENS = 128000;
const TOKENS_PER_WORKER_TOOL_CALL = 650;
const TASK_ID_RE = /^[A-Za-z0-9._-]+$/;

const QODER_MODEL_PRESETS = [
  { id: "Qwen4-Max", tag: "旗舰均衡 · 默认推荐" },
  { id: "Ultimate", tag: "极致推理 · 复杂攻坚" },
  { id: "Auto", tag: "智能路由 · 自动选模" },
  { id: "Fast", tag: "极速响应 · 轻量秒回" },
  { id: "Efficient", tag: "高性价比 · 批量搬砖" },
  { id: "DeepSeek-V4-Pro", tag: "深度代码 · 逻辑推演" },
  { id: "Kimi-K3.1-Pro", tag: "超长上下文 · 跨仓审计" },
  { id: "GLM-5.4", tag: "智谱旗舰 · 稳健编码" },
  { id: "Sonus", tag: "Sonus · 深度分析" },
  { id: "Cantus", tag: "Cantus · 快速执行" },
  { id: "Qwen3.8-Max", tag: "通义 3.8 Max" },
  { id: "Qwen3.8-Flash", tag: "通义 3.8 极速" },
  { id: "DeepSeek-Flash", tag: "DeepSeek 极速" },
  { id: "GLM-5.3", tag: "GLM 5.3" },
  { id: "GLM-5.3-Flash", tag: "GLM 5.3 极速" },
  { id: "MiniMax-M4", tag: "MiniMax M4" },
  { id: "MiniMax-M3.1-Flash", tag: "MiniMax 极速" },
  { id: "Step-5", tag: "阶跃 Step-5" },
  { id: "MiMo-V2.6-Pro", tag: "MiMo V2.6 Pro" },
];

const EFFORT_OPTIONS = [
  { id: "max", label: "max" },
  { id: "xhigh", label: "xhigh" },
  { id: "high", label: "high" },
  { id: "medium", label: "med" },
  { id: "low", label: "low" },
];

// Progression tiers based on cumulative offloaded context tokens
const RANK_TIERS = [
  { level: 1, min: 0, badge: "🌱", title: "实习小工", motto: "刚领安全帽，随时准备接单" },
  { level: 2, min: 100_000, badge: "🧱", title: "熟练砖侠", motto: "手脚麻利，脏活累活一把抓" },
  { level: 3, min: 500_000, badge: "🔨", title: "金牌包工头", motto: "多路并发带队，主脑安心喝茶" },
  { level: 4, min: 2_000_000, badge: "🛡️", title: "算力守门员", motto: "百万级噪音拦在门外，寸土不让" },
  { level: 5, min: 6_000_000, badge: "👑", title: "赛博鲁班", motto: "鬼斧神工，替主脑省下整座矿山" },
  { level: 6, min: 20_000_000, badge: "🪐", title: "不朽力神", motto: "算力永动机，传说级打工人" },
];

function computeRank(totalTokens) {
  const val = Math.max(0, Number(totalTokens) || 0);
  let idx = 0;
  for (let i = 0; i < RANK_TIERS.length; i++) {
    if (val >= RANK_TIERS[i].min) idx = i;
  }
  const cur = RANK_TIERS[idx];
  const next = RANK_TIERS[idx + 1] || null;
  let progressPct = 100;
  if (next) {
    const span = Math.max(1, next.min - cur.min);
    progressPct = Math.min(100, Math.max(2, Math.round(((val - cur.min) / span) * 100)));
  }
  return {
    level: cur.level,
    badge: cur.badge,
    title: cur.title,
    motto: cur.motto,
    currentTokens: val,
    nextTitle: next ? next.title : null,
    nextMinTokens: next ? next.min : null,
    progressPct,
  };
}

function resolvePaths(env = process.env, homeDir = os.homedir()) {
  const xdgConfig = (env.XDG_CONFIG_HOME || "").trim();
  const xdgCache = (env.XDG_CACHE_HOME || "").trim();
  const cacheBase = xdgCache || path.join(homeDir, ".cache");
  const stateFile = (env.LIGONG_STATE_FILE || "").trim()
    || path.join(xdgConfig || path.join(homeDir, ".config"), "ligong", "state.json");
  const runsDir = (env.LIGONG_RUNS_DIR || "").trim()
    || path.join(cacheBase, "ligong", "runs");
  const statsFile = (env.LIGONG_STATS_FILE || "").trim()
    || path.join(cacheBase, "ligong", "stats.jsonl");
  const modelsCacheFile = (env.LIGONG_MODELS_CACHE_FILE || "").trim()
    || path.join(cacheBase, "ligong", "models_cache.json");
  const codexHome = (env.CODEX_HOME || "").trim() || path.join(homeDir, ".codex");
  return { stateFile, runsDir, statsFile, modelsCacheFile, codexHome, homeDir };
}

function readJsonSafe(filePath) {
  try {
    if (!fs.existsSync(filePath)) return null;
    return JSON.parse(fs.readFileSync(filePath, "utf8"));
  } catch {
    return null;
  }
}

function atomicWriteJson(filePath, obj) {
  const dir = path.dirname(filePath);
  fs.mkdirSync(dir, { recursive: true, mode: 0o700 });
  const tmp = path.join(dir, `.tmp-${process.pid}-${Date.now()}-${Math.random().toString(16).slice(2)}`);
  try {
    fs.writeFileSync(tmp, JSON.stringify(obj, null, 2) + "\n", { encoding: "utf8", mode: 0o600 });
    fs.renameSync(tmp, filePath);
  } finally {
    try {
      if (fs.existsSync(tmp)) fs.unlinkSync(tmp);
    } catch {
      // ignore cleanup error
    }
  }
}

function isPidAlive(pid) {
  const n = Number(pid);
  if (!Number.isInteger(n) || n <= 0) return false;
  try {
    process.kill(n, 0);
    return true;
  } catch (err) {
    return Boolean(err && err.code === "EPERM");
  }
}

function formatTokenShort(tokens) {
  const n = Math.max(0, Math.round(Number(tokens) || 0));
  if (n >= 1_000_000) return `${(Math.round(n / 100_000) / 10).toFixed(1)}M`;
  if (n >= 1_000) return `${(Math.round(n / 100) / 10).toFixed(1)}k`;
  return String(n);
}

function formatDurationShort(sec) {
  const s = Math.max(0, Math.round(Number(sec) || 0));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  const rem = s % 60;
  if (m < 60) return rem > 0 ? `${m}m${rem}s` : `${m}m`;
  const h = Math.floor(m / 60);
  return `${h}h${m % 60}m`;
}

// Coarse minute-granularity duration for tooltips so hover popovers NEVER flicker every second!
function formatDurationCoarse(sec) {
  const s = Math.max(0, Math.round(Number(sec) || 0));
  if (s < 60) return "<1m";
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m`;
  return `${Math.floor(m / 60)}h${m % 60}m`;
}

function cleanActivity(raw) {
  if (!raw || typeof raw !== "string") return "starting…";
  let s = raw.replace(/\s+/g, " ").trim();
  s = s.replace(/^turn\s+\d+:\s*/i, "");
  if (s.startsWith("tool:")) s = `🔧 ${s.slice(5).trim()}`;
  else if (s.startsWith("thinking:")) s = `💭 ${s.slice(9).trim()}`;
  else if (s.startsWith("text:")) s = `💬 ${s.slice(5).trim()}`;
  return s.length > 72 ? `${s.slice(0, 71)}…` : s;
}

function readWorkerPreferences(stateFile) {
  const data = readJsonSafe(stateFile) || {};
  const enabled = data.enabled !== false;
  const defaultBackend = String(data.default_backend || "qoder").trim().toLowerCase() === "codex"
    ? "codex"
    : "qoder";
  const qoderModel = String(data.default_model || "").trim() || "Qwen4-Max";
  const qoderEffort = String(data.default_reasoning_effort || "").trim() || "max";
  const codexModel = String(data.codex_model || "").trim();
  const codexEffort = String(data.codex_reasoning_effort || "").trim() || "high";
  const activeModel = defaultBackend === "codex" ? (codexModel || "Codex 默认") : qoderModel;
  const activeEffort = defaultBackend === "codex" ? codexEffort : qoderEffort;

  return {
    enabled,
    mode: enabled ? "on" : "off",
    defaultBackend,
    qoderModel,
    qoderEffort,
    codexModel,
    codexEffort,
    activeModel,
    activeEffort,
  };
}

function readGlobalMode(stateFile) {
  const prefs = readWorkerPreferences(stateFile);
  return { enabled: prefs.enabled, mode: prefs.mode };
}

// Instant (<1ms) zero-subprocess persistence for Worker backend / model / effort!
function writeWorkerPreferences(stateFile, patch = {}) {
  const existing = readJsonSafe(stateFile);
  const merged = existing && typeof existing === "object" && !Array.isArray(existing)
    ? { ...existing }
    : {};
  if (merged.enabled === undefined) merged.enabled = true;

  if (patch.reset) {
    delete merged.default_backend;
    delete merged.default_model;
    delete merged.default_reasoning_effort;
    delete merged.codex_model;
    delete merged.codex_reasoning_effort;
  } else {
    let targetBackend = String(
      patch.backend || merged.default_backend || "qoder"
    ).trim().toLowerCase();
    if (targetBackend !== "codex") targetBackend = "qoder";

    if (patch.backend) {
      merged.default_backend = targetBackend;
    }

    if (patch.model !== undefined) {
      const m = String(patch.model || "").trim();
      if (targetBackend === "codex") {
        if (m) merged.codex_model = m;
        else delete merged.codex_model;
      } else if (m) {
        merged.default_model = m;
      }
    }

    if (patch.effort !== undefined) {
      const eff = String(patch.effort || "").trim();
      if (targetBackend === "codex") {
        if (eff && eff !== "default") merged.codex_reasoning_effort = eff;
        else delete merged.codex_reasoning_effort;
      } else if (eff) {
        merged.default_reasoning_effort = eff;
      }
    }
  }

  merged.updated_at = Math.round(Date.now()) / 1000;
  atomicWriteJson(stateFile, merged);
  return readWorkerPreferences(stateFile);
}

function readCodexLocalModels(codexHome) {
  const found = [];
  const seen = new Set();
  const pushSlug = (slug, tag) => {
    const s = String(slug || "").trim();
    if (!s || seen.has(s)) return;
    seen.add(s);
    found.push({ id: s, label: tag ? `${s} · ${tag}` : s });
  };

  try {
    const cfgPath = path.join(codexHome, "config.toml");
    if (fs.existsSync(cfgPath)) {
      const raw = fs.readFileSync(cfgPath, "utf8");
      const m = raw.match(/^\s*model\s*=\s*"([^"]+)"/m);
      if (m && m[1]) pushSlug(m[1], "当前配置");
    }
  } catch {
    // ignore
  }

  try {
    const cache = readJsonSafe(path.join(codexHome, "models_cache.json"));
    if (cache && Array.isArray(cache.models)) {
      for (const item of cache.models) {
        if (item && typeof item.slug === "string") pushSlug(item.slug, "");
      }
    }
  } catch {
    // ignore
  }

  return found;
}

function readAvailableModels({ modelsCacheFile, codexHome, prefs }) {
  const presetTagMap = new Map(QODER_MODEL_PRESETS.map((p) => [p.id, p.tag]));
  const qoderList = [];
  const seenQoder = new Set();
  const addQoder = (id, tag) => {
    const clean = String(id || "").trim();
    if (!clean || seenQoder.has(clean)) return;
    seenQoder.add(clean);
    const t = tag || presetTagMap.get(clean) || "";
    qoderList.push({ id: clean, label: t ? `${clean} · ${t}` : clean });
  };

  // Put user's saved model & presets cleanly ordered
  for (const preset of QODER_MODEL_PRESETS) {
    addQoder(preset.id, preset.tag);
  }
  const cachedQoder = readJsonSafe(modelsCacheFile);
  if (cachedQoder && Array.isArray(cachedQoder.models)) {
    for (const m of cachedQoder.models) addQoder(m, "");
  }
  if (prefs && prefs.qoderModel) addQoder(prefs.qoderModel, "当前选择");

  const codexList = [{ id: "", label: "跟随 Codex 默认配置" }];
  const discoveredCodex = readCodexLocalModels(codexHome);
  const seenCodex = new Set([""]);
  for (const item of discoveredCodex) {
    if (!seenCodex.has(item.id)) {
      seenCodex.add(item.id);
      codexList.push(item);
    }
  }
  if (prefs && prefs.codexModel && !seenCodex.has(prefs.codexModel)) {
    codexList.push({ id: prefs.codexModel, label: `${prefs.codexModel} · 当前选择` });
  }

  return { qoderModels: qoderList, codexModels: codexList };
}

function saveModelsCache(modelsCacheFile, models) {
  if (!Array.isArray(models) || models.length === 0) return;
  atomicWriteJson(modelsCacheFile, {
    updated_at: Math.round(Date.now() / 1000),
    models: models.map((m) => String(m || "").trim()).filter(Boolean),
  });
}

// Instant (<1ms) zero-subprocess cooperative stop: writes `<runsDir>/<taskId>/stop.request`
// which `engine.py` polls every 0.5s, triggering SIGINT -> preserving all written files & git_diff!
function requestGracefulStop(runsDir, taskId) {
  if (!taskId || !TASK_ID_RE.test(taskId)) {
    return { ok: false, error: "无效的任务 ID" };
  }
  const jobDir = path.join(runsDir, taskId);
  try {
    if (!fs.existsSync(jobDir) || fs.lstatSync(jobDir).isSymbolicLink()) {
      return { ok: false, error: `未找到任务目录: ${taskId}` };
    }
    if (fs.existsSync(path.join(jobDir, "result.json"))) {
      return { ok: true, alreadyDone: true, status: "completed" };
    }
    atomicWriteJson(path.join(jobDir, "stop.request"), {
      task_id: taskId,
      requested_at: Math.round(Date.now()) / 1000,
    });
    return { ok: true, status: "stopping" };
  } catch (err) {
    return { ok: false, error: err.message };
  }
}

function entryTokens(obj) {
  const reported = Number(obj.reported_input_tokens || 0) + Number(obj.reported_output_tokens || 0);
  const toolFloor = Number(obj.tool_calls_completed || 0) * TOKENS_PER_WORKER_TOOL_CALL;
  const ratioEst = Number(obj.context_usage_ratio || 0) > 0
    ? Math.round(Number(obj.context_usage_ratio) * CONTEXT_WINDOW_TOKENS)
    : 0;
  const fallback = Number(obj.estimated_prompt_tokens || 0) + Number(obj.estimated_output_tokens || 0);
  return reported > 0 ? reported : Math.max(ratioEst, toolFloor, fallback);
}

function localDateKey(d) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function makeBucket() {
  return {
    tasks: 0,
    completed: 0,
    timeouts: 0,
    failed: 0,
    turns: 0,
    toolCalls: 0,
    durationSeconds: 0,
    contextTokens: 0,
    _models: new Map(),
  };
}

function accumulateBucket(bucket, obj, ctx, turns, tools, durSec) {
  bucket.tasks += 1;
  if (obj.status === "completed") bucket.completed += 1;
  else if (obj.status === "timeout") bucket.timeouts += 1;
  else bucket.failed += 1;
  bucket.turns += turns;
  bucket.toolCalls += tools;
  bucket.durationSeconds += durSec;
  bucket.contextTokens += ctx;

  const modelName = String(obj.model || "Qwen4-Max").trim() || "Qwen4-Max";
  let mRec = bucket._models.get(modelName);
  if (!mRec) {
    mRec = {
      model: modelName,
      tasks: 0,
      completed: 0,
      timeouts: 0,
      turns: 0,
      durationSeconds: 0,
      contextTokens: 0,
    };
    bucket._models.set(modelName, mRec);
  }
  mRec.tasks += 1;
  if (obj.status === "completed") mRec.completed += 1;
  else if (obj.status === "timeout") mRec.timeouts += 1;
  mRec.turns += turns;
  mRec.durationSeconds += durSec;
  mRec.contextTokens += ctx;
}

function finalizeBucket(bucket) {
  const totalCtx = Math.max(1, bucket.contextTokens);
  const byModel = Array.from(bucket._models.values())
    .sort((a, b) => b.contextTokens - a.contextTokens || b.tasks - a.tasks)
    .map((m) => ({
      model: m.model,
      tasks: m.tasks,
      completed: m.completed,
      timeouts: m.timeouts,
      turns: m.turns,
      durationSeconds: Math.round(m.durationSeconds),
      contextTokens: m.contextTokens,
      sharePct: bucket.contextTokens > 0
        ? Math.max(1, Math.round((m.contextTokens / totalCtx) * 100))
        : Math.round((m.tasks / Math.max(1, bucket.tasks)) * 100),
    }));
  return {
    tasks: bucket.tasks,
    completed: bucket.completed,
    timeouts: bucket.timeouts,
    failed: bucket.failed,
    turns: bucket.turns,
    toolCalls: bucket.toolCalls,
    durationSeconds: Math.round(bucket.durationSeconds),
    contextTokens: bucket.contextTokens,
    byModel,
  };
}

function readStatsLedger(statsFile, nowDate) {
  const todayRaw = makeBucket();
  const days7Raw = makeBucket();
  const days30Raw = makeBucket();
  const allTimeRaw = makeBucket();

  const dailyBuckets = [];
  const bucketMap = new Map();

  for (let i = 6; i >= 0; i--) {
    const dt = new Date(nowDate.getFullYear(), nowDate.getMonth(), nowDate.getDate() - i);
    const key = localDateKey(dt);
    const label = i === 0 ? "今" : `${dt.getMonth() + 1}/${dt.getDate()}`;
    const item = { key, label, tasks: 0, turns: 0, contextTokens: 0 };
    dailyBuckets.push(item);
    bucketMap.set(key, item);
  }

  const todayKey = localDateKey(nowDate);
  const nowSec = nowDate.getTime() / 1000;
  const cutoff7 = nowSec - 7 * 86400;
  const cutoff30 = nowSec - 30 * 86400;

  if (fs.existsSync(statsFile)) {
    try {
      const raw = fs.readFileSync(statsFile, "utf8");
      for (const line of raw.split("\n")) {
        const trimmed = line.trim();
        if (!trimmed) continue;
        let obj;
        try {
          obj = JSON.parse(trimmed);
        } catch {
          continue;
        }
        if (!obj || typeof obj !== "object") continue;
        const ctx = entryTokens(obj);
        const turns = Number(obj.turns_completed || 0);
        const tools = Number(obj.tool_calls_completed || 0);
        const dur = Number(obj.duration_seconds || 0);

        accumulateBucket(allTimeRaw, obj, ctx, turns, tools, dur);

        if (typeof obj.timestamp === "number") {
          if (obj.timestamp >= cutoff30) {
            accumulateBucket(days30Raw, obj, ctx, turns, tools, dur);
          }
          if (obj.timestamp >= cutoff7) {
            accumulateBucket(days7Raw, obj, ctx, turns, tools, dur);
          }
          const dKey = localDateKey(new Date(obj.timestamp * 1000));
          if (dKey === todayKey) {
            accumulateBucket(todayRaw, obj, ctx, turns, tools, dur);
          }
          const b = bucketMap.get(dKey);
          if (b) {
            b.tasks += 1;
            b.turns += turns;
            b.contextTokens += ctx;
          }
        }
      }
    } catch {
      // ignore transient read errors
    }
  }

  const allTime = finalizeBucket(allTimeRaw);
  return {
    today: finalizeBucket(todayRaw),
    days7: finalizeBucket(days7Raw),
    days30: finalizeBucket(days30Raw),
    allTime,
    daily7: dailyBuckets,
    rank: computeRank(allTime.contextTokens),
  };
}

// Fast tail reader for `<runsDir>/<taskId>/events.jsonl` — powers the zero-terminal Live Stream Drawer!
function readJobLiveEvents(runsDir, taskId, maxEvents = 80) {
  if (!taskId || !TASK_ID_RE.test(taskId)) {
    return { taskId: taskId || "", events: [], totalParsed: 0 };
  }
  const evPath = path.join(runsDir, taskId, "events.jsonl");
  if (!fs.existsSync(evPath)) {
    return { taskId, events: [], totalParsed: 0 };
  }

  let chunk = "";
  try {
    const st = fs.statSync(evPath);
    const maxBytes = 256 * 1024;
    if (st.size <= maxBytes) {
      chunk = fs.readFileSync(evPath, "utf8");
    } else {
      const fd = fs.openSync(evPath, "r");
      try {
        const buf = Buffer.alloc(maxBytes);
        const read = fs.readSync(fd, buf, 0, maxBytes, st.size - maxBytes);
        chunk = buf.slice(0, read).toString("utf8");
        const firstNl = chunk.indexOf("\n");
        if (firstNl !== -1) chunk = chunk.slice(firstNl + 1);
      } finally {
        fs.closeSync(fd);
      }
    }
  } catch {
    return { taskId, events: [], totalParsed: 0 };
  }

  const parsed = [];
  const rawLines = chunk.split("\n");
  // Ignore trailing incomplete line if file doesn't end with newline
  const completeLines = chunk.endsWith("\n") ? rawLines : rawLines.slice(0, -1);

  for (const line of completeLines) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    let ev;
    try {
      ev = JSON.parse(trimmed);
    } catch {
      continue;
    }
    if (!ev || typeof ev !== "object") continue;
    const tools = Array.isArray(ev.tools) ? ev.tools.map((t) => String(t)).filter(Boolean) : [];
    parsed.push({
      kind: String(ev.kind || "info"),
      turn: ev.turn != null ? Number(ev.turn) : null,
      time: String(ev.time || ""),
      elapsedSeconds: typeof ev.elapsed_seconds === "number" ? Math.round(ev.elapsed_seconds) : null,
      thinking: typeof ev.thinking === "string" ? ev.thinking.trim() : "",
      text: typeof ev.text === "string" ? ev.text.trim() : "",
      tools,
      activity: typeof ev.activity === "string" ? ev.activity.trim() : "",
      status: typeof ev.status === "string" ? ev.status : "",
      model: typeof ev.model === "string" ? ev.model : "",
      effort: typeof ev.reasoning_effort === "string" ? ev.reasoning_effort : "",
    });
  }

  return {
    taskId,
    events: parsed.slice(-maxEvents),
    totalParsed: parsed.length,
  };
}

function readSnapshot(opts = {}) {
  const nowSec = opts.nowSec || Date.now() / 1000;
  const { stateFile, runsDir, statsFile, modelsCacheFile, codexHome } = resolvePaths(
    opts.env,
    opts.homeDir
  );
  const prefs = readWorkerPreferences(stateFile);
  const catalogs = readAvailableModels({ modelsCacheFile, codexHome, prefs });

  const activeJobs = [];
  const activeDir = path.join(runsDir, ".active");
  const seenIds = new Set();

  if (fs.existsSync(activeDir)) {
    try {
      for (const name of fs.readdirSync(activeDir)) {
        if (!TASK_ID_RE.test(name)) continue;
        const jobDir = path.join(runsDir, name);
        const meta = readJsonSafe(path.join(jobDir, "meta.json"));
        const hasResult = fs.existsSync(path.join(jobDir, "result.json"));
        const pid = meta && (meta.worker_pid || meta.pid);
        if (meta && meta.status === "running" && !hasResult && isPidAlive(pid)) {
          seenIds.add(name);
          activeJobs.push(normalizeJob(name, meta, null, jobDir, nowSec, true));
        }
      }
    } catch {
      // ignore
    }
  }

  activeJobs.sort((a, b) => (b.startedAt || 0) - (a.startedAt || 0));

  const recentJobs = [];
  if (fs.existsSync(runsDir)) {
    try {
      const candidates = [];
      for (const entry of fs.readdirSync(runsDir, { withFileTypes: true })) {
        if (entry.name.startsWith(".") || !entry.isDirectory() || seenIds.has(entry.name)) continue;
        if (!TASK_ID_RE.test(entry.name)) continue;
        const jobDir = path.join(runsDir, entry.name);
        try {
          const st = fs.statSync(jobDir);
          candidates.push({ name: entry.name, jobDir, mtimeMs: st.mtimeMs });
        } catch {
          // ignore
        }
      }
      candidates.sort((a, b) => b.mtimeMs - a.mtimeMs);
      for (const item of candidates.slice(0, opts.recentLimit || 8)) {
        const meta = readJsonSafe(path.join(item.jobDir, "meta.json"));
        const result = readJsonSafe(path.join(item.jobDir, "result.json"));
        if (!meta && !result) continue;
        recentJobs.push(normalizeJob(item.name, meta, result, item.jobDir, nowSec, false));
      }
    } catch {
      // ignore
    }
  }

  const ledger = readStatsLedger(statsFile, opts.nowDate || new Date());

  // Automatically attach live stream events for the focused task (or primary active task)
  const streamTargetId = opts.streamTaskId
    || (activeJobs[0] && activeJobs[0].taskId)
    || null;
  const liveStream = streamTargetId
    ? readJobLiveEvents(runsDir, streamTargetId, opts.maxStreamEvents || 70)
    : null;

  return {
    enabled: prefs.enabled,
    mode: prefs.mode,
    prefs,
    catalogs,
    effortOptions: EFFORT_OPTIONS,
    activeJobs,
    recentJobs,
    liveStream,
    todayStats: ledger.today,
    days7Stats: ledger.days7,
    days30Stats: ledger.days30,
    allTimeStats: ledger.allTime,
    daily7: ledger.daily7,
    rank: ledger.rank,
    paths: { stateFile, runsDir, statsFile, modelsCacheFile },
  };
}

function normalizeJob(taskId, meta, result, jobDir, nowSec, isRunning) {
  const src = result || meta || {};
  const startedAt = Number((meta && meta.started_at) || src.started_at || nowSec);
  const finishedAt = Number(src.finished_at || (meta && meta.finished_at) || 0);
  const durationSeconds = src.duration_seconds != null
    ? Number(src.duration_seconds)
    : Math.max(0, (isRunning ? nowSec : (finishedAt || nowSec)) - startedAt);

  let status = isRunning ? "running" : String(src.status || "completed");
  if (!isRunning && status === "running") {
    const pid = meta && (meta.worker_pid || meta.pid);
    status = pid && isPidAlive(pid) ? "running" : "crashed";
  }

  const worktreePath = (meta && meta.worktree_path) || src.worktree_path || null;
  const repoDir = (meta && meta.repo_dir) || src.repo_dir || null;
  const branch = (meta && meta.branch) || src.branch || null;
  const worktreeExists = Boolean(worktreePath && fs.existsSync(worktreePath));
  const usage = (result && result.usage) || {};

  return {
    taskId,
    label: (meta && meta.label) || src.label || taskId,
    status,
    backend: src.backend || (meta && meta.backend) || "qoder",
    model: src.model || (meta && meta.model) || "Qwen4-Max",
    turns: Number(src.turns_completed || (meta && meta.turns_completed) || 0),
    durationSeconds,
    durationCoarse: formatDurationCoarse(durationSeconds),
    lastActivity: cleanActivity((meta && meta.last_activity) || src.last_activity),
    rawActivity: (meta && meta.last_activity) || src.last_activity || "",
    readOnly: Boolean((meta && meta.read_only) || src.read_only),
    detached: Boolean(meta && meta.detached),
    progressFile: (meta && meta.progress_file) || src.progress_file || path.join(jobDir, "progress.md"),
    resultFile: path.join(jobDir, "result.json"),
    repoDir,
    worktreePath,
    branch,
    hasPendingWorktree: !isRunning && worktreeExists && Boolean(repoDir && branch),
    offloadHint: usage.offload_hint || "",
    startedAt,
  };
}

// Compute a structural digest for tooltip updates: ignores per-second `durationSeconds` ticks
// so an open hover card NEVER blinks unless state/model/turns/activity actually changed!
function computeTooltipSignature(snapshot) {
  return JSON.stringify({
    enabled: snapshot.enabled,
    prefs: snapshot.prefs
      ? [snapshot.prefs.defaultBackend, snapshot.prefs.activeModel, snapshot.prefs.activeEffort]
      : null,
    todayTasks: snapshot.todayStats.tasks,
    todayCtx: snapshot.todayStats.contextTokens,
    rankLv: snapshot.rank.level,
    active: snapshot.activeJobs.map((j) => [j.taskId, j.turns, j.lastActivity, j.durationCoarse]),
    recent: snapshot.recentJobs.slice(0, 4).map((j) => [j.taskId, j.status, j.hasPendingWorktree]),
  });
}

// Flicker-free status bar capsule:
// - Fixed-width icon (`⚡` / `$(loading~spin) 🔨` / `☕`) — no emoji swapping!
// - Minute-granularity or turn-only text — no per-second width jitter!
function formatStatusBarPresentation(snapshot, showToday = true) {
  const activeCount = snapshot.activeJobs.length;
  if (activeCount > 0) {
    const totalTurns = snapshot.activeJobs.reduce((acc, j) => acc + (j.turns || 0), 0);
    const workerLabel = activeCount === 1
      ? `搬砖中 · ${totalTurns}轮`
      : `${activeCount}路搬砖 · ${totalTurns}轮`;
    return {
      text: `$(loading~spin) 🔨 力工 ${workerLabel}`,
      tone: "working",
    };
  }

  if (!snapshot.enabled) {
    return {
      text: "☕ 力工 · 摸鱼中 (OFF)",
      tone: "off",
    };
  }

  if (showToday && snapshot.todayStats.tasks > 0 && snapshot.todayStats.contextTokens >= 1000) {
    return {
      text: `⚡ 力工 · 待命 (${formatTokenShort(snapshot.todayStats.contextTokens)})`,
      tone: "on",
    };
  }

  return {
    text: "⚡ 力工 · 待命",
    tone: "on",
  };
}

module.exports = {
  EFFORT_OPTIONS,
  QODER_MODEL_PRESETS,
  RANK_TIERS,
  cleanActivity,
  computeRank,
  computeTooltipSignature,
  formatDurationCoarse,
  formatDurationShort,
  formatStatusBarPresentation,
  formatTokenShort,
  isPidAlive,
  readAvailableModels,
  readGlobalMode,
  readJobLiveEvents,
  readSnapshot,
  readStatsLedger,
  readWorkerPreferences,
  requestGracefulStop,
  resolvePaths,
  saveModelsCache,
  writeWorkerPreferences,
};
