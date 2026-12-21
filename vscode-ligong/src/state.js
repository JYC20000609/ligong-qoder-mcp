"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");

const CONTEXT_WINDOW_TOKENS = 128000;
const TOKENS_PER_WORKER_TOOL_CALL = 650;
const TASK_ID_RE = /^[A-Za-z0-9._-]+$/;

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
  const stateFile = (env.LIGONG_STATE_FILE || "").trim()
    || path.join(xdgConfig || path.join(homeDir, ".config"), "ligong", "state.json");
  const runsDir = (env.LIGONG_RUNS_DIR || "").trim()
    || path.join(xdgCache || path.join(homeDir, ".cache"), "ligong", "runs");
  const statsFile = (env.LIGONG_STATS_FILE || "").trim()
    || path.join(xdgCache || path.join(homeDir, ".cache"), "ligong", "stats.jsonl");
  return { stateFile, runsDir, statsFile, homeDir };
}

function readJsonSafe(filePath) {
  try {
    if (!fs.existsSync(filePath)) return null;
    return JSON.parse(fs.readFileSync(filePath, "utf8"));
  } catch {
    return null;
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

function readGlobalMode(stateFile) {
  const data = readJsonSafe(stateFile);
  if (data && data.enabled === false) return { enabled: false, mode: "off" };
  return { enabled: true, mode: "on" };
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

function readStatsLedger(statsFile, nowDate) {
  const today = { tasks: 0, turns: 0, contextTokens: 0 };
  const allTime = { tasks: 0, turns: 0, contextTokens: 0 };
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
        allTime.tasks += 1;
        allTime.turns += turns;
        allTime.contextTokens += ctx;

        if (typeof obj.timestamp === "number") {
          const dKey = localDateKey(new Date(obj.timestamp * 1000));
          if (dKey === todayKey) {
            today.tasks += 1;
            today.turns += turns;
            today.contextTokens += ctx;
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

  return {
    today,
    allTime,
    daily7: dailyBuckets,
    rank: computeRank(allTime.contextTokens),
  };
}

function readSnapshot(opts = {}) {
  const nowSec = opts.nowSec || Date.now() / 1000;
  const { stateFile, runsDir, statsFile } = resolvePaths(opts.env, opts.homeDir);
  const modeInfo = readGlobalMode(stateFile);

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

  return {
    enabled: modeInfo.enabled,
    mode: modeInfo.mode,
    activeJobs,
    recentJobs,
    todayStats: ledger.today,
    allTimeStats: ledger.allTime,
    daily7: ledger.daily7,
    rank: ledger.rank,
    paths: { stateFile, runsDir, statsFile },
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
// so an open hover card NEVER blinks unless state/turns/activity actually changed!
function computeTooltipSignature(snapshot) {
  return JSON.stringify({
    enabled: snapshot.enabled,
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
  RANK_TIERS,
  cleanActivity,
  computeRank,
  computeTooltipSignature,
  formatDurationCoarse,
  formatDurationShort,
  formatStatusBarPresentation,
  formatTokenShort,
  isPidAlive,
  readGlobalMode,
  readSnapshot,
  readStatsLedger,
  resolvePaths,
};
