"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");

const {
  cleanActivity,
  computeRank,
  computeTooltipSignature,
  formatDurationShort,
  formatStatusBarPresentation,
  formatTokenShort,
  readJobLiveEvents,
  readSnapshot,
  requestGracefulStop,
  writeWorkerPreferences,
} = require("../src/state");
const { buildStudioHtml } = require("../src/studioHtml");

function makeSandbox() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "ligong-vsx-test-"));
  const stateFile = path.join(root, "config", "ligong", "state.json");
  const runsDir = path.join(root, "cache", "ligong", "runs");
  const statsFile = path.join(root, "cache", "ligong", "stats.jsonl");
  const modelsCacheFile = path.join(root, "cache", "ligong", "models_cache.json");
  const codexHome = path.join(root, ".codex");
  fs.mkdirSync(path.dirname(stateFile), { recursive: true });
  fs.mkdirSync(path.join(runsDir, ".active"), { recursive: true });
  fs.mkdirSync(codexHome, { recursive: true });
  const env = {
    LIGONG_STATE_FILE: stateFile,
    LIGONG_RUNS_DIR: runsDir,
    LIGONG_STATS_FILE: statsFile,
    LIGONG_MODELS_CACHE_FILE: modelsCacheFile,
    CODEX_HOME: codexHome,
  };
  return { root, stateFile, runsDir, statsFile, modelsCacheFile, codexHome, env };
}

test("idle ON vs OFF presentation, per-model stats breakdown, and rank progression", () => {
  const sb = makeSandbox();
  try {
    let snap = readSnapshot({ env: sb.env, homeDir: sb.root });
    assert.equal(snap.enabled, true);
    assert.equal(formatStatusBarPresentation(snap).text, "⚡ 力工 · 待命");
    assert.equal(snap.rank.level, 1);

    const now = new Date();
    const row = {
      task_id: "q-done1",
      model: "Ultimate",
      status: "completed",
      turns_completed: 44,
      tool_calls_completed: 60, // 60 * 650 = 39,000
      duration_seconds: 85,
      context_usage_ratio: 0.1,
      timestamp: now.getTime() / 1000,
    };
    const oldRow = {
      task_id: "q-old",
      model: "Qwen4-Max",
      status: "completed",
      turns_completed: 200,
      duration_seconds: 420,
      reported_input_tokens: 2_200_000,
      timestamp: now.getTime() / 1000 - 3 * 86400,
    };
    fs.writeFileSync(
      sb.statsFile,
      JSON.stringify(oldRow) + "\n" + JSON.stringify(row) + "\n",
      "utf8"
    );

    snap = readSnapshot({ env: sb.env, homeDir: sb.root, nowDate: now });
    assert.equal(snap.todayStats.tasks, 1);
    assert.equal(snap.todayStats.contextTokens, 39000);
    assert.equal(snap.allTimeStats.tasks, 2);
    assert.equal(snap.days7Stats.byModel.length, 2);
    assert.equal(snap.days7Stats.byModel[0].model, "Qwen4-Max");
    assert.equal(snap.days7Stats.byModel[1].model, "Ultimate");
    assert.equal(snap.rank.level, 4); // >= 2M -> 算力守门员
    assert.equal(snap.rank.title, "算力守门员");
    assert.equal(snap.daily7.length, 7);
    assert.equal(formatStatusBarPresentation(snap).text, "⚡ 力工 · 待命 (39.0k)");

    fs.writeFileSync(sb.stateFile, JSON.stringify({ enabled: false }), "utf8");
    snap = readSnapshot({ env: sb.env, homeDir: sb.root, nowDate: now });
    assert.equal(snap.enabled, false);
    const offPres = formatStatusBarPresentation(snap);
    assert.equal(offPres.tone, "off");
    assert.match(offPres.text, /摸鱼中 \(OFF\)/);
  } finally {
    fs.rmSync(sb.root, { recursive: true, force: true });
  }
});

test("instant model/backend/effort preferences persistence & live events tail reader", () => {
  const sb = makeSandbox();
  try {
    fs.writeFileSync(sb.stateFile, JSON.stringify({ enabled: false }), "utf8");
    let prefs = writeWorkerPreferences(sb.stateFile, {
      backend: "qoder",
      model: "DeepSeek-V4-Pro",
      effort: "high",
    });
    assert.equal(prefs.enabled, false); // preserves global mode!
    assert.equal(prefs.defaultBackend, "qoder");
    assert.equal(prefs.qoderModel, "DeepSeek-V4-Pro");
    assert.equal(prefs.qoderEffort, "high");
    assert.equal(prefs.activeModel, "DeepSeek-V4-Pro");

    prefs = writeWorkerPreferences(sb.stateFile, {
      backend: "codex",
      model: "gpt-5-codex",
      effort: "xhigh",
    });
    assert.equal(prefs.defaultBackend, "codex");
    assert.equal(prefs.activeModel, "gpt-5-codex");
    assert.equal(prefs.qoderModel, "DeepSeek-V4-Pro"); // preserved for Qoder!

    const taskId = "q-stream1";
    const jobDir = path.join(sb.runsDir, taskId);
    fs.mkdirSync(jobDir, { recursive: true });
    const evLines = [
      JSON.stringify({ kind: "start", time: "18:00:01", model: "DeepSeek-V4-Pro", reasoning_effort: "high" }),
      JSON.stringify({ kind: "turn", turn: 1, time: "18:00:04", thinking: "Inspecting auth flow", tools: ["Read(src/auth.py)"] }),
      JSON.stringify({ kind: "done", status: "completed", time: "18:00:12", elapsed_seconds: 11 }),
      '{"kind":"turn","incomplete":', // trailing half-written line must be safely ignored
    ].join("\n");
    fs.writeFileSync(path.join(jobDir, "events.jsonl"), evLines, "utf8");

    const live = readJobLiveEvents(sb.runsDir, taskId);
    assert.equal(live.events.length, 3);
    assert.equal(live.events[1].thinking, "Inspecting auth flow");
    assert.deepEqual(live.events[1].tools, ["Read(src/auth.py)"]);

    // Cooperative stop writes stop.request for running jobs and detects already-finished jobs
    const runId = "q-running9";
    fs.mkdirSync(path.join(sb.runsDir, runId), { recursive: true });
    const stopRes = requestGracefulStop(sb.runsDir, runId);
    assert.equal(stopRes.ok, true);
    assert.equal(stopRes.status, "stopping");
    assert.equal(fs.existsSync(path.join(sb.runsDir, runId, "stop.request")), true);
  } finally {
    fs.rmSync(sb.root, { recursive: true, force: true });
  }
});

test("flicker-free active worker capsule & tooltip signature ignores per-second ticks", () => {
  const sb = makeSandbox();
  try {
    const baseSec = 1_800_000_000;
    const activeId = "q-live01";
    const activeJobDir = path.join(sb.runsDir, activeId);
    fs.mkdirSync(activeJobDir, { recursive: true });
    fs.writeFileSync(path.join(sb.runsDir, ".active", activeId), "", "utf8");
    fs.writeFileSync(
      path.join(activeJobDir, "meta.json"),
      JSON.stringify({
        task_id: activeId,
        label: "feat-rate-limiter",
        status: "running",
        model: "Qwen4-Max",
        turns_completed: 18,
        started_at: baseSec - 70, // 1m10s
        last_activity: "turn 18: tool:Bash(pytest -q)",
        pid: process.pid,
      }),
      "utf8"
    );

    const wtDir = path.join(sb.root, "wt-pending");
    fs.mkdirSync(wtDir, { recursive: true });
    const doneId = "q-done02";
    const doneJobDir = path.join(sb.runsDir, doneId);
    fs.mkdirSync(doneJobDir, { recursive: true });
    fs.writeFileSync(
      path.join(doneJobDir, "result.json"),
      JSON.stringify({
        task_id: doneId,
        status: "completed",
        turns_completed: 11,
        duration_seconds: 92,
        repo_dir: sb.root,
        worktree_path: wtDir,
        branch: "qoder/feat-auth",
        usage: { offload_hint: "本轮省 ~32.0k tok (~61%)" },
      }),
      "utf8"
    );

    const snap1 = readSnapshot({ env: sb.env, homeDir: sb.root, nowSec: baseSec });
    const snap2 = readSnapshot({ env: sb.env, homeDir: sb.root, nowSec: baseSec + 15 });

    // Status bar text and tooltip signature MUST remain identical across 15s of elapsed seconds!
    assert.equal(formatStatusBarPresentation(snap1).text, formatStatusBarPresentation(snap2).text);
    assert.match(formatStatusBarPresentation(snap1).text, /搬砖中 · 18轮$/);
    assert.equal(computeTooltipSignature(snap1), computeTooltipSignature(snap2));

    assert.equal(snap1.recentJobs[0].hasPendingWorktree, true);
    assert.equal(snap1.recentJobs[0].branch, "qoder/feat-auth");
  } finally {
    fs.rmSync(sb.root, { recursive: true, force: true });
  }
});

test("studio HTML renders model switcher, inline drawers, and extension spawns zero terminals", () => {
  assert.equal(formatTokenShort(950), "950");
  assert.equal(formatTokenShort(38420), "38.4k");
  assert.equal(formatTokenShort(1450000), "1.5M");
  assert.equal(formatDurationShort(125), "2m5s");
  assert.equal(cleanActivity("turn 5: thinking:Checking edge cases"), "💭 Checking edge cases");
  assert.equal(computeRank(6_500_000).title, "赛博鲁班");

  const html = buildStudioHtml("nonce123");
  assert.match(html, /力工引擎/);
  assert.match(html, /modelSelect/);
  assert.match(html, /liveDrawer/);
  assert.match(html, /statsDrawer/);
  assert.match(html, /nonce-nonce123/);

  const extSrc = fs.readFileSync(path.join(__dirname, "../src/extension.js"), "utf8");
  assert.doesNotMatch(extSrc, /createTerminal/);
});
