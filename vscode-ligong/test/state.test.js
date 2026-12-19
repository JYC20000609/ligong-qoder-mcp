"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");

const {
  cleanActivity,
  formatDurationShort,
  formatStatusBarPresentation,
  formatTokenShort,
  readSnapshot,
} = require("../src/state");

function makeSandbox() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "ligong-vsx-test-"));
  const stateFile = path.join(root, "config", "ligong", "state.json");
  const runsDir = path.join(root, "cache", "ligong", "runs");
  const statsFile = path.join(root, "cache", "ligong", "stats.jsonl");
  fs.mkdirSync(path.dirname(stateFile), { recursive: true });
  fs.mkdirSync(path.join(runsDir, ".active"), { recursive: true });
  const env = {
    LIGONG_STATE_FILE: stateFile,
    LIGONG_RUNS_DIR: runsDir,
    LIGONG_STATS_FILE: statsFile,
  };
  return { root, stateFile, runsDir, statsFile, env };
}

test("idle ON vs OFF presentation and today stats summary", () => {
  const sb = makeSandbox();
  try {
    // Default ON without stats
    let snap = readSnapshot({ env: sb.env, homeDir: sb.root });
    assert.equal(snap.enabled, true);
    assert.equal(formatStatusBarPresentation(snap, 0).text, "⚡ 力工 · 待命");

    // Add today's stats entry (with subagent tool floor)
    const now = new Date();
    const row = {
      task_id: "q-done1",
      status: "completed",
      turns_completed: 44,
      tool_calls_completed: 60, // 60 * 650 = 39,000 > 0.1 * 128k
      context_usage_ratio: 0.1,
      timestamp: now.getTime() / 1000,
    };
    fs.writeFileSync(sb.statsFile, JSON.stringify(row) + "\n", "utf8");

    snap = readSnapshot({ env: sb.env, homeDir: sb.root, nowDate: now });
    assert.equal(snap.todayStats.tasks, 1);
    assert.equal(snap.todayStats.contextTokens, 39000);
    assert.equal(formatStatusBarPresentation(snap, 0).text, "⚡ 力工 · 待命 (39.0k)");

    // Switch OFF -> slacking capsule
    fs.writeFileSync(sb.stateFile, JSON.stringify({ enabled: false }), "utf8");
    snap = readSnapshot({ env: sb.env, homeDir: sb.root, nowDate: now });
    assert.equal(snap.enabled, false);
    const offPres = formatStatusBarPresentation(snap, 0);
    assert.equal(offPres.tone, "off");
    assert.match(offPres.text, /摸鱼中 \(OFF\)/);
  } finally {
    fs.rmSync(sb.root, { recursive: true, force: true });
  }
});

test("active worker detection with live PID and pending worktree detection", () => {
  const sb = makeSandbox();
  try {
    const nowSec = Date.now() / 1000;
    // 1) Active running job using current process.pid (guaranteed alive)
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
        started_at: nowSec - 75,
        last_activity: "turn 18: tool:Bash(pytest -q)",
        pid: process.pid,
      }),
      "utf8"
    );

    // 2) Finished job with an unmerged existing worktree directory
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

    const snap = readSnapshot({ env: sb.env, homeDir: sb.root, nowSec });
    assert.equal(snap.activeJobs.length, 1);
    assert.equal(snap.activeJobs[0].label, "feat-rate-limiter");
    assert.equal(snap.activeJobs[0].lastActivity, "🔧 Bash(pytest -q)");

    const workingPres = formatStatusBarPresentation(snap, 2);
    assert.equal(workingPres.tone, "working");
    assert.match(workingPres.text, /搬砖中 · 18轮 \(1m15s\)/);

    assert.equal(snap.recentJobs.length, 1);
    assert.equal(snap.recentJobs[0].hasPendingWorktree, true);
    assert.equal(snap.recentJobs[0].branch, "qoder/feat-auth");
  } finally {
    fs.rmSync(sb.root, { recursive: true, force: true });
  }
});

test("formatting helpers stay compact and clean", () => {
  assert.equal(formatTokenShort(950), "950");
  assert.equal(formatTokenShort(38420), "38.4k");
  assert.equal(formatTokenShort(1450000), "1.5M");
  assert.equal(formatDurationShort(42), "42s");
  assert.equal(formatDurationShort(125), "2m5s");
  assert.equal(cleanActivity("turn 5: thinking:Checking edge cases"), "💭 Checking edge cases");
});
