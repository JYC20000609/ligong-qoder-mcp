"use strict";

const vscode = require("vscode");
const cp = require("child_process");
const crypto = require("crypto");
const fs = require("fs");
const os = require("os");
const path = require("path");
const {
  computeTooltipSignature,
  formatDurationShort,
  formatStatusBarPresentation,
  formatTokenShort,
  readSnapshot,
  resolvePaths,
} = require("./state");
const { buildStudioHtml } = require("./studioHtml");

const POLL_MS = 2500;
const WATCH_DEBOUNCE_MS = 350;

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

// Calm, zero-flicker hover card (uses coarse minute duration & only re-assigns when signature changes!)
function buildHoverMarkdown(snapshot) {
  const md = new vscode.MarkdownString("", true);
  md.isTrusted = true;
  md.supportHtml = true;

  const modeBadge = snapshot.enabled
    ? "**🟢 自动派工 ON**"
    : "**☕ 摸鱼休假 OFF (大脑直做)**";
  const toggleAction = snapshot.enabled
    ? `[⏸️ 切到摸鱼 (OFF)](${cmdUri("ligong.turnOff")})`
    : `[⚡ 唤醒上工 (ON)](${cmdUri("ligong.turnOn")})`;

  md.appendMarkdown(
    `### ${snapshot.rank.badge} Ligong · ${snapshot.rank.title} \`Lv.${snapshot.rank.level}\`\n\n`
  );
  md.appendMarkdown(
    `${modeBadge} &nbsp;·&nbsp; ${toggleAction} &nbsp;·&nbsp; [🎮 打开力工工坊](${cmdUri("ligong.openStudio")})\n\n`
  );

  if (snapshot.todayStats.tasks > 0 || snapshot.allTimeStats.tasks > 0) {
    md.appendMarkdown(
      `📊 **今日**：${snapshot.todayStats.tasks} 单 / ${snapshot.todayStats.turns} 轮 (**~${formatTokenShort(snapshot.todayStats.contextTokens)}**) &nbsp;·&nbsp; ` +
      `**累计**：~${formatTokenShort(snapshot.allTimeStats.contextTokens)} tok\n\n`
    );
  }

  md.appendMarkdown(`---\n\n`);

  if (snapshot.activeJobs.length > 0) {
    md.appendMarkdown(`#### 🔥 正在搬砖 (${snapshot.activeJobs.length} 路)\n\n`);
    for (const job of snapshot.activeJobs.slice(0, 4)) {
      const tag = job.readOnly ? "🔍 只读" : "🔨 编码";
      const traceLink = `[📄 Trace](${cmdUri("ligong.openProgress", job.progressFile)})`;
      const watchLink = `[📺 盯盘](${cmdUri("ligong.watchTerminal", job.taskId)})`;
      md.appendMarkdown(
        `- **\`${escapeMd(job.label)}\`** (${tag} · **${job.turns} 轮** · ${job.durationCoarse}) — ${traceLink} · ${watchLink}  \n` +
        `  <sub>${escapeMd(job.lastActivity)}</sub>\n`
      );
    }
    md.appendMarkdown(`\n`);
  } else {
    md.appendMarkdown(
      snapshot.enabled
        ? `_🍵 4 个小工位正在泡茶待命，点「打开力工工坊」查看微缩工位与段位账本。_\n\n`
        : `_🏖️ 全员休假中，点击上方「唤醒上工」恢复自动省额度模式。_\n\n`
    );
  }

  const pendingWorktrees = snapshot.recentJobs.filter((j) => j.hasPendingWorktree);
  if (pendingWorktrees.length > 0) {
    md.appendMarkdown(`#### 🌿 待合并分支 (${pendingWorktrees.length})\n\n`);
    for (const job of pendingWorktrees.slice(0, 3)) {
      md.appendMarkdown(
        `- **\`${escapeMd(job.branch)}\`** — [🔀 合并](${cmdUri("ligong.mergeJob", job.taskId)}) · [🧹 清理](${cmdUri("ligong.cleanJob", job.taskId)})\n`
      );
    }
    md.appendMarkdown(`\n`);
  }

  if (snapshot.recentJobs.length > 0) {
    md.appendMarkdown(`#### 🕒 最近交工\n\n`);
    for (const job of snapshot.recentJobs.slice(0, 3)) {
      const icon = job.status === "completed" ? "✅" : job.status === "timeout" ? "⏱️" : "❌";
      const hint = job.offloadHint ? ` · \`${escapeMd(job.offloadHint)}\`` : "";
      md.appendMarkdown(
        `- ${icon} **\`${escapeMd(job.label)}\`** — ${job.turns}轮 / ${formatDurationShort(job.durationSeconds)}${hint} · [Trace](${cmdUri("ligong.openProgress", job.progressFile)})\n`
      );
    }
  }

  return md;
}

function makeNonce() {
  return crypto.randomBytes(16).toString("base64");
}

function activate(context) {
  const statusBar = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 98);
  statusBar.name = "Ligong Worker Studio";
  // Clicking the status bar opens the playful Webview Studio directly!
  statusBar.command = "ligong.openStudio";
  context.subscriptions.push(statusBar);

  let lastSnapshot = readSnapshot();
  let lastBarText = "";
  let lastBarTone = "";
  let lastTooltipSig = "";
  let pollTimer = null;
  let debounceTimer = null;

  const webviews = new Set();
  let standalonePanel = null;

  function broadcastToWebviews(snap) {
    for (const wv of webviews) {
      try {
        wv.postMessage({ type: "snapshot", snapshot: snap });
      } catch {
        // ignore disposed webviews
      }
    }
  }

  function handleWebviewMessage(msg) {
    if (!msg || typeof msg !== "object") return;
    switch (msg.type) {
      case "ready":
        broadcastToWebviews(readSnapshot());
        break;
      case "toggleMode":
        vscode.commands.executeCommand("ligong.toggleMode");
        break;
      case "openProgress":
        vscode.commands.executeCommand("ligong.openProgress", msg.filePath);
        break;
      case "watchTerminal":
        vscode.commands.executeCommand("ligong.watchTerminal", msg.taskId);
        break;
      case "mergeJob":
        vscode.commands.executeCommand("ligong.mergeJob", msg.taskId);
        break;
      case "cleanJob":
        vscode.commands.executeCommand("ligong.cleanJob", msg.taskId);
        break;
      case "showStats":
        vscode.commands.executeCommand("ligong.showStats");
        break;
      default:
        break;
    }
  }

  // Register Activity Bar / Sidebar Webview View
  const studioProvider = {
    resolveWebviewView(webviewView) {
      const wv = webviewView.webview;
      wv.options = { enableScripts: true };
      wv.html = buildStudioHtml(makeNonce());
      webviews.add(wv);
      wv.onDidReceiveMessage(handleWebviewMessage);
      webviewView.onDidDispose(() => webviews.delete(wv));
      wv.postMessage({ type: "snapshot", snapshot: lastSnapshot });
    },
  };
  context.subscriptions.push(
    vscode.window.registerWebviewViewProvider("ligong.studioView", studioProvider, {
      webviewOptions: { retainContextWhenHidden: true },
    })
  );

  function render() {
    lastSnapshot = readSnapshot();
    const showToday = vscode.workspace
      .getConfiguration("ligong")
      .get("showTodaySavingsInStatusBar", true);
    const pres = formatStatusBarPresentation(lastSnapshot, showToday);

    // Only mutate StatusBar properties when value ACTUALLY changed -> zero DOM repaint jitter!
    if (pres.text !== lastBarText) {
      statusBar.text = pres.text;
      lastBarText = pres.text;
    }
    if (pres.tone !== lastBarTone) {
      // Never set jarring warningBackground — keep subtle native capsule like Codex / GitLens
      statusBar.backgroundColor = undefined;
      statusBar.color = pres.tone === "off"
        ? new vscode.ThemeColor("disabledForeground")
        : undefined;
      lastBarTone = pres.tone;
    }

    const tipSig = computeTooltipSignature(lastSnapshot);
    if (tipSig !== lastTooltipSig) {
      statusBar.tooltip = buildHoverMarkdown(lastSnapshot);
      lastTooltipSig = tipSig;
    }

    statusBar.show();
    broadcastToWebviews(lastSnapshot);
  }

  function requestRefreshDebounced() {
    if (debounceTimer) clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => {
      debounceTimer = null;
      render();
    }, WATCH_DEBOUNCE_MS);
  }

  // Watch ONLY lightweight state transitions (state.json dir & runs/.active dir), debounced!
  const { stateFile, runsDir } = resolvePaths();
  for (const watchDir of [path.dirname(stateFile), path.join(runsDir, ".active")]) {
    try {
      fs.mkdirSync(watchDir, { recursive: true, mode: 0o700 });
      const watcher = fs.watch(watchDir, { persistent: false }, requestRefreshDebounced);
      context.subscriptions.push({ dispose: () => watcher.close() });
    } catch {
      // Polling fallback covers everything
    }
  }

  pollTimer = setInterval(render, POLL_MS);
  context.subscriptions.push({
    dispose: () => {
      if (pollTimer) clearInterval(pollTimer);
      if (debounceTimer) clearTimeout(debounceTimer);
    },
  });

  async function setMode(enable) {
    try {
      await runLigongCli([enable ? "on" : "off"]);
      render();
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
    vscode.commands.registerCommand("ligong.openStudio", async () => {
      // Prefer revealing the sidebar Studio view; fall back to a sleek beside-editor panel if unavailable
      try {
        await vscode.commands.executeCommand("ligong.studioView.focus");
        render();
        return;
      } catch {
        // Fallback panel
      }
      if (standalonePanel) {
        standalonePanel.reveal(vscode.ViewColumn.Beside);
        render();
        return;
      }
      standalonePanel = vscode.window.createWebviewPanel(
        "ligongStudioPanel",
        "⚡ Ligong 力工工坊",
        vscode.ViewColumn.Beside,
        { enableScripts: true, retainContextWhenHidden: true }
      );
      standalonePanel.webview.html = buildStudioHtml(makeNonce());
      webviews.add(standalonePanel.webview);
      standalonePanel.webview.onDidReceiveMessage(handleWebviewMessage);
      standalonePanel.onDidDispose(() => {
        webviews.delete(standalonePanel.webview);
        standalonePanel = null;
      });
      render();
    }),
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
        render();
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
        render();
        vscode.window.showInformationMessage(`🧹 已清理 ${taskId} 的 worktree`);
      } catch (err) {
        vscode.window.showErrorMessage(`清理 ${taskId} 失败: ${err.message}`);
      }
    }),
    vscode.commands.registerCommand("ligong.stopJob", async (taskId) => {
      if (!taskId) return;
      try {
        await runLigongCli(["stop", taskId]);
        render();
        vscode.window.showInformationMessage(`🛑 已向 ${taskId} 发送停止信号`);
      } catch (err) {
        vscode.window.showErrorMessage(`停止 ${taskId} 失败: ${err.message}`);
      }
    }),
    vscode.commands.registerCommand("ligong.quickMenu", async () => {
      const snap = readSnapshot();
      const items = [
        {
          label: "$(Broadcast) 打开「力工工坊」可视化侧边栏",
          description: `${snap.rank.badge} ${snap.rank.title} Lv.${snap.rank.level}`,
          run: () => vscode.commands.executeCommand("ligong.openStudio"),
        },
        snap.enabled
          ? {
              label: "$(coffee) 切到摸鱼模式 (ligong off)",
              description: "当前：🟢 自动派工 ON",
              run: () => setMode(false),
            }
          : {
              label: "$(zap) 唤醒力工上工 (ligong on)",
              description: "当前：⏸️ 摸鱼暂停 OFF",
              run: () => setMode(true),
            },
        {
          label: "$(graph) 查看近 7 天节省与工作量统计",
          description: `累计分担 ~${formatTokenShort(snap.allTimeStats.contextTokens)} tok`,
          run: () => vscode.commands.executeCommand("ligong.showStats"),
        },
      ];
      const picked = await vscode.window.showQuickPick(items, {
        title: "⚡ Ligong 快捷菜单",
      });
      if (picked && typeof picked.run === "function") await picked.run();
    })
  );

  render();
}

function deactivate() {}

module.exports = { activate, deactivate };
