"use strict";

const vscode = require("vscode");
const cp = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");
const {
  formatDurationShort,
  formatStatusBarPresentation,
  formatTokenShort,
  readSnapshot,
  resolvePaths,
} = require("./state");

const IDLE_POLL_MS = 3000;
const ACTIVE_TICK_MS = 1000;

function resolveLigongBin() {
  const configured = vscode.workspace
    .getConfiguration("ligong")
    .get("binaryPath", "ligong")
    .trim();
  if (configured && configured !== "ligong") {
    return configured.startsWith("~/")
      ? path.join(os.homedir(), configured.slice(2))
      : configured;
  }
  const localBin = path.join(os.homedir(), ".local", "bin", "ligong");
  if (fs.existsSync(localBin)) return localBin;
  return "ligong";
}

function runLigongCli(args) {
  const bin = resolveLigongBin();
  return new Promise((resolve, reject) => {
    cp.execFile(bin, args, { timeout: 20000, maxBuffer: 2 * 1024 * 1024 }, (err, stdout, stderr) => {
      let parsed = null;
      try {
        parsed = stdout && stdout.trim() ? JSON.parse(stdout) : null;
      } catch {
        parsed = null;
      }
      if (err) {
        const msg = (parsed && parsed.error) || (stderr && stderr.trim()) || err.message;
        reject(new Error(msg));
        return;
      }
      resolve({ stdout, parsed });
    });
  });
}

function escapeMd(text) {
  return String(text || "")
    .replace(/\\/g, "\\\\")
    .replace(/\|/g, "\\|")
    .replace(/\[/g, "\\[")
    .replace(/\]/g, "\\]")
    .replace(/`/g, "'");
}

function cmdUri(command, argObj) {
  if (argObj === undefined) return `command:${command}`;
  return `command:${command}?${encodeURIComponent(JSON.stringify([argObj]))}`;
}

function buildHoverMarkdown(snapshot) {
  const md = new vscode.MarkdownString("", true);
  md.isTrusted = true;
  md.supportHtml = true;

  const modeBadge = snapshot.enabled
    ? "**🟢 自动派工开启 (Quota-Saver ON)**"
    : "**⏸️ 已暂停 · 大脑全速直做 (Turbo OFF)**";
  const toggleAction = snapshot.enabled
    ? `[⏸️ 切到摸鱼模式 (OFF)](${cmdUri("ligong.turnOff")})`
    : `[⚡ 唤醒力工上工 (ON)](${cmdUri("ligong.turnOn")})`;

  md.appendMarkdown(`### ⚡ Ligong 力工控制台\n\n`);
  md.appendMarkdown(`${modeBadge} &nbsp;·&nbsp; ${toggleAction} &nbsp;·&nbsp; [🎛️ 面板](${cmdUri("ligong.quickMenu")})\n\n`);

  if (snapshot.todayStats.tasks > 0) {
    md.appendMarkdown(
      `📊 **今日战绩**：已完成 **${snapshot.todayStats.tasks}** 单 · 共 **${snapshot.todayStats.turns}** 轮 · 分担上下文 **~${formatTokenShort(snapshot.todayStats.contextTokens)} tok** &nbsp;[详情](${cmdUri("ligong.showStats")})\n\n`
    );
  }

  md.appendMarkdown(`---\n\n`);

  if (snapshot.activeJobs.length > 0) {
    md.appendMarkdown(`#### 🔥 正在搬砖 (${snapshot.activeJobs.length} 路并发)\n\n`);
    for (const job of snapshot.activeJobs.slice(0, 5)) {
      const tag = job.readOnly ? "🔍 只读" : "🛠️ 编码";
      const traceLink = `[📄 Trace](${cmdUri("ligong.openProgress", job.progressFile)})`;
      const watchLink = `[📺 终端实时看](${cmdUri("ligong.watchTerminal", job.taskId)})`;
      const stopLink = job.detached ? ` · [🛑 停止](${cmdUri("ligong.stopJob", job.taskId)})` : "";
      md.appendMarkdown(
        `- **\`${escapeMd(job.label)}\`** (${tag} · \`${escapeMd(job.model)}\`) — **${job.turns} 轮** · \`${formatDurationShort(job.durationSeconds)}\`  \n` +
        `  <sub>${escapeMd(job.lastActivity)}</sub> · ${traceLink} · ${watchLink}${stopLink}\n`
      );
    }
    md.appendMarkdown(`\n`);
  } else {
    md.appendMarkdown(
      snapshot.enabled
        ? `_当前没有在跑的力工任务，主力大脑随时可派单。_\n\n`
        : `_当前为大脑直做模式；点击上方「唤醒力工上工」或执行 \`ligong on\` 恢复自动省额度。_\n\n`
    );
  }

  const pendingWorktrees = snapshot.recentJobs.filter((j) => j.hasPendingWorktree);
  if (pendingWorktrees.length > 0) {
    md.appendMarkdown(`#### 🌿 待收口隔离分支 (${pendingWorktrees.length})\n\n`);
    for (const job of pendingWorktrees.slice(0, 3)) {
      md.appendMarkdown(
        `- **\`${escapeMd(job.branch)}\`** (\`${job.taskId}\`) — ` +
        `[🔀 一键 Merge](${cmdUri("ligong.mergeJob", job.taskId)}) · ` +
        `[🧹 清理](${cmdUri("ligong.cleanJob", job.taskId)}) · ` +
        `[📄 Trace](${cmdUri("ligong.openProgress", job.progressFile)})\n`
      );
    }
    md.appendMarkdown(`\n`);
  }

  if (snapshot.recentJobs.length > 0) {
    md.appendMarkdown(`#### 🕒 最近交工\n\n`);
    for (const job of snapshot.recentJobs.slice(0, 4)) {
      const icon = job.status === "completed" ? "✅" : job.status === "timeout" ? "⏱️" : "❌";
      const hint = job.offloadHint ? ` · \`${escapeMd(job.offloadHint)}\`` : "";
      md.appendMarkdown(
        `- ${icon} **\`${escapeMd(job.label)}\`** — ${job.turns}轮 / ${formatDurationShort(job.durationSeconds)}${hint} · ` +
        `[Trace](${cmdUri("ligong.openProgress", job.progressFile)})\n`
      );
    }
  }

  return md;
}

function activate(context) {
  const statusBar = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 98);
  statusBar.name = "Ligong Worker Status";
  statusBar.command = "ligong.quickMenu";
  context.subscriptions.push(statusBar);

  let frameIdx = 0;
  let lastSnapshot = readSnapshot();
  let timer = null;

  function render(refreshDisk = true) {
    if (refreshDisk) {
      lastSnapshot = readSnapshot();
    } else if (lastSnapshot.activeJobs.length > 0) {
      const nowSec = Date.now() / 1000;
      for (const j of lastSnapshot.activeJobs) {
        j.durationSeconds = Math.max(0, nowSec - j.startedAt);
      }
    }

    const showToday = vscode.workspace
      .getConfiguration("ligong")
      .get("showTodaySavingsInStatusBar", true);
    const pres = formatStatusBarPresentation(lastSnapshot, frameIdx, showToday);
    statusBar.text = pres.text;

    if (pres.tone === "working") {
      statusBar.backgroundColor = new vscode.ThemeColor("statusBarItem.warningBackground");
      statusBar.color = undefined;
    } else if (pres.tone === "off") {
      statusBar.backgroundColor = undefined;
      statusBar.color = new vscode.ThemeColor("disabledForeground");
    } else {
      statusBar.backgroundColor = undefined;
      statusBar.color = undefined;
    }

    statusBar.tooltip = buildHoverMarkdown(lastSnapshot);
    statusBar.show();
    scheduleNextTick();
  }

  function scheduleNextTick() {
    if (timer) clearTimeout(timer);
    const delay = lastSnapshot.activeJobs.length > 0 ? ACTIVE_TICK_MS : IDLE_POLL_MS;
    timer = setTimeout(() => {
      frameIdx = (frameIdx + 1) % 64;
      render(true);
    }, delay);
  }

  // Watch state.json & runs/.active directory when present for instant UI reaction
  const { stateFile, runsDir } = resolvePaths();
  for (const watchDir of [path.dirname(stateFile), path.join(runsDir, ".active"), runsDir]) {
    try {
      fs.mkdirSync(watchDir, { recursive: true, mode: 0o700 });
      const watcher = fs.watch(watchDir, { persistent: false }, () => render(true));
      context.subscriptions.push({ dispose: () => watcher.close() });
    } catch {
      // Polling fallback handles missing/unwatchable paths cleanly
    }
  }

  context.subscriptions.push({
    dispose: () => {
      if (timer) clearTimeout(timer);
    },
  });

  async function setMode(enable) {
    try {
      await runLigongCli([enable ? "on" : "off"]);
      render(true);
      vscode.window.setStatusBarMessage(
        enable
          ? "⚡ 力工已上工：全局自动省额度模式开启 (ON)"
          : "☕ 力工去摸鱼了：已切换至大脑全速直做模式 (OFF)",
        4000
      );
    } catch (err) {
      vscode.window.showErrorMessage(`Ligong 切换模式失败: ${err.message}`);
    }
  }

  context.subscriptions.push(
    vscode.commands.registerCommand("ligong.turnOn", () => setMode(true)),
    vscode.commands.registerCommand("ligong.turnOff", () => setMode(false)),
    vscode.commands.registerCommand("ligong.toggleMode", () => {
      const snap = readSnapshot();
      return setMode(!snap.enabled);
    }),
    vscode.commands.registerCommand("ligong.openProgress", async (filePath) => {
      let target = filePath;
      if (!target) {
        const snap = readSnapshot();
        const latest = snap.activeJobs[0] || snap.recentJobs[0];
        target = latest && latest.progressFile;
      }
      if (!target || !fs.existsSync(target)) {
        vscode.window.showInformationMessage("暂无可打开的 Ligong 任务 Trace 文件。");
        return;
      }
      const doc = await vscode.workspace.openTextDocument(vscode.Uri.file(target));
      await vscode.window.showTextDocument(doc, { preview: true });
    }),
    vscode.commands.registerCommand("ligong.watchTerminal", (taskId) => {
      const bin = resolveLigongBin();
      const quoted = bin.includes(" ") ? `"${bin}"` : bin;
      const cmd = taskId ? `${quoted} watch ${taskId}` : `${quoted} watch`;
      const term = vscode.window.createTerminal({ name: taskId ? `⚡ Ligong (${taskId})` : "⚡ Ligong Watch" });
      term.show(true);
      term.sendText(cmd, true);
    }),
    vscode.commands.registerCommand("ligong.showStats", () => {
      const bin = resolveLigongBin();
      const quoted = bin.includes(" ") ? `"${bin}"` : bin;
      const term = vscode.window.createTerminal({ name: "📊 Ligong Stats" });
      term.show(true);
      term.sendText(`${quoted} stats --days 7`, true);
    }),
    vscode.commands.registerCommand("ligong.mergeJob", async (taskId) => {
      if (!taskId) return;
      const choice = await vscode.window.showInformationMessage(
        `合并任务 ${taskId} 的隔离分支回主仓库并清理 worktree？`,
        { modal: false },
        "合并 (Merge)"
      );
      if (choice !== "合并 (Merge)") return;
      try {
        const { parsed } = await runLigongCli(["merge", taskId]);
        render(true);
        vscode.window.showInformationMessage(
          `✅ 已合并 ${taskId}${parsed && parsed.merged_commit ? ` (${String(parsed.merged_commit).slice(0, 7)})` : ""}`
        );
      } catch (err) {
        vscode.window.showErrorMessage(`合并 ${taskId} 失败: ${err.message}`);
      }
    }),
    vscode.commands.registerCommand("ligong.cleanJob", async (taskId) => {
      if (!taskId) return;
      const choice = await vscode.window.showWarningMessage(
        `强制清理任务 ${taskId} 的隔离 worktree 与临时分支（未合并改动将丢弃）？`,
        "确认清理"
      );
      if (choice !== "确认清理") return;
      try {
        await runLigongCli(["clean", taskId, "--force"]);
        render(true);
        vscode.window.showInformationMessage(`🧹 已清理 ${taskId} 的 worktree`);
      } catch (err) {
        vscode.window.showErrorMessage(`清理 ${taskId} 失败: ${err.message}`);
      }
    }),
    vscode.commands.registerCommand("ligong.stopJob", async (taskId) => {
      if (!taskId) return;
      try {
        await runLigongCli(["stop", taskId]);
        render(true);
        vscode.window.showInformationMessage(`🛑 已向 ${taskId} 发送停止信号`);
      } catch (err) {
        vscode.window.showErrorMessage(`停止 ${taskId} 失败: ${err.message}`);
      }
    }),
    vscode.commands.registerCommand("ligong.quickMenu", async () => {
      const snap = readSnapshot();
      const items = [];

      if (snap.enabled) {
        items.push({
          label: "$(coffee) 切到摸鱼模式 (ligong off)",
          description: "当前：🟢 自动派工 ON",
          detail: "主模型额度充裕时使用 —— 暂停自动派单与运行时 Hook，全速由主大脑直做",
          run: () => setMode(false),
        });
      } else {
        items.push({
          label: "$(zap) 唤醒力工上工 (ligong on)",
          description: "当前：⏸️ 摸鱼暂停 OFF",
          detail: "恢复 Phase-0 自动委派与运行时防失忆 Hook，用本地 Worker 省主大脑高价额度",
          run: () => setMode(true),
        });
      }

      if (snap.activeJobs.length > 0) {
        items.push({
          label: "正在搬砖的力工",
          kind: vscode.QuickPickItemKind.Separator,
        });
        for (const job of snap.activeJobs) {
          items.push({
            label: `$(sync~spin) ${job.label} · ${job.turns}轮 (${formatDurationShort(job.durationSeconds)})`,
            description: `${job.model} · 打开实时 Trace`,
            detail: job.lastActivity,
            run: () => vscode.commands.executeCommand("ligong.openProgress", job.progressFile),
          });
          items.push({
            label: `$(terminal) 在终端实时追踪 ${job.taskId}`,
            description: `ligong watch ${job.taskId}`,
            run: () => vscode.commands.executeCommand("ligong.watchTerminal", job.taskId),
          });
        }
      }

      const pending = snap.recentJobs.filter((j) => j.hasPendingWorktree);
      if (pending.length > 0) {
        items.push({
          label: "待收口的隔离 Worktree",
          kind: vscode.QuickPickItemKind.Separator,
        });
        for (const job of pending.slice(0, 4)) {
          items.push({
            label: `$(git-merge) 合并 ${job.branch}`,
            description: job.taskId,
            detail: `ligong merge ${job.taskId}`,
            run: () => vscode.commands.executeCommand("ligong.mergeJob", job.taskId),
          });
          items.push({
            label: `$(trash) 清理 ${job.branch}`,
            description: job.taskId,
            detail: `ligong clean ${job.taskId} --force`,
            run: () => vscode.commands.executeCommand("ligong.cleanJob", job.taskId),
          });
        }
      }

      if (snap.recentJobs.length > 0) {
        items.push({
          label: "最近交工记录",
          kind: vscode.QuickPickItemKind.Separator,
        });
        for (const job of snap.recentJobs.slice(0, 5)) {
          const icon = job.status === "completed" ? "$(check)" : job.status === "timeout" ? "$(watch)" : "$(error)";
          items.push({
            label: `${icon} ${job.label} (${job.turns}轮 · ${formatDurationShort(job.durationSeconds)})`,
            description: job.offloadHint || job.model,
            detail: `查看完整思考链与工具记录: ${job.progressFile}`,
            run: () => vscode.commands.executeCommand("ligong.openProgress", job.progressFile),
          });
        }
      }

      items.push(
        { label: "工具与统计", kind: vscode.QuickPickItemKind.Separator },
        {
          label: "$(graph) 查看近 7 天节省与工作量统计",
          description: `今日已跑 ${snap.todayStats.tasks} 单 (~${formatTokenShort(snap.todayStats.contextTokens)} tok)`,
          run: () => vscode.commands.executeCommand("ligong.showStats"),
        },
        {
          label: "$(pulse) 打开 ligong watch 实时流",
          description: "在底部终端流式查看思考过程",
          run: () => vscode.commands.executeCommand("ligong.watchTerminal"),
        }
      );

      const picked = await vscode.window.showQuickPick(items, {
        title: "⚡ Ligong (力工) — 快捷控制台",
        placeHolder: "一键切换 ON/OFF、查看实时搬砖进度、合并隔离分支或看节省账单",
        matchOnDescription: true,
        matchOnDetail: true,
      });
      if (picked && typeof picked.run === "function") {
        await picked.run();
      }
    })
  );

  render(true);
}

function deactivate() {}

module.exports = { activate, deactivate };
