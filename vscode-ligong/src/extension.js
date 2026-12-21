"use strict";

const vscode = require("vscode");
const cp = require("child_process");
const crypto = require("crypto");
const fs = require("fs");
const os = require("os");
const path = require("path");
const {
  EFFORT_OPTIONS,
  computeTooltipSignature,
  formatDurationShort,
  formatStatusBarPresentation,
  formatTokenShort,
  readSnapshot,
  requestGracefulStop,
  resolvePaths,
  saveModelsCache,
  writeWorkerPreferences,
} = require("./state");
const { buildStudioHtml } = require("./studioHtml");

const POLL_IDLE_MS = 2800;
const POLL_ACTIVE_MS = 1200;
const WATCH_DEBOUNCE_MS = 300;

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

// Calm, zero-flicker, zero-terminal hover card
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
  const prefs = snapshot.prefs || { defaultBackend: "qoder", activeModel: "Qwen4-Max", activeEffort: "max" };
  const backendTag = prefs.defaultBackend === "codex" ? "Codex" : "Qoder";

  md.appendMarkdown(
    `### ${snapshot.rank.badge} Ligong · ${snapshot.rank.title} \`Lv.${snapshot.rank.level}\`\n\n`
  );
  md.appendMarkdown(
    `${modeBadge} &nbsp;·&nbsp; ${toggleAction} &nbsp;·&nbsp; [🎮 力工工坊](${cmdUri("ligong.openStudio")})\n\n`
  );
  md.appendMarkdown(
    `⚙️ **引擎**：\`${escapeMd(prefs.activeModel)}\` (${backendTag} · \`${escapeMd(prefs.activeEffort)}\`) &nbsp;·&nbsp; [🎛️ 换模型](${cmdUri("ligong.switchModel")})\n\n`
  );

  if (snapshot.todayStats.tasks > 0 || snapshot.allTimeStats.tasks > 0) {
    md.appendMarkdown(
      `📊 **今日**：${snapshot.todayStats.tasks} 单 / ${snapshot.todayStats.turns} 轮 (**~${formatTokenShort(snapshot.todayStats.contextTokens)}**) &nbsp;·&nbsp; ` +
      `**累计**：~${formatTokenShort(snapshot.allTimeStats.contextTokens)} tok &nbsp;·&nbsp; [详单](${cmdUri("ligong.showStats")})\n\n`
    );
  }

  md.appendMarkdown(`---\n\n`);

  if (snapshot.activeJobs.length > 0) {
    md.appendMarkdown(`#### 🔥 正在搬砖 (${snapshot.activeJobs.length} 路)\n\n`);
    for (const job of snapshot.activeJobs.slice(0, 4)) {
      const tag = job.readOnly ? "🔍 只读" : "🔨 编码";
      const traceLink = `[📄 Trace](${cmdUri("ligong.openProgress", job.progressFile)})`;
      const watchLink = `[📡 面板盯盘](${cmdUri("ligong.watchTask", job.taskId)})`;
      const stopLink = `[🛑 收工](${cmdUri("ligong.stopJob", job.taskId)})`;
      md.appendMarkdown(
        `- **\`${escapeMd(job.label)}\`** (${tag} · \`${escapeMd(job.model)}\` · **${job.turns} 轮** · ${job.durationCoarse}) — ${watchLink} · ${traceLink} · ${stopLink}  \n` +
        `  <sub>${escapeMd(job.lastActivity)}</sub>\n`
      );
    }
    md.appendMarkdown(`\n`);
  } else {
    md.appendMarkdown(
      snapshot.enabled
        ? `_🍵 4 个小工位正在泡茶待命，点「力工工坊」直切模型或查看实时工位。_\n\n`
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
        `- ${icon} **\`${escapeMd(job.label)}\`** (\`${escapeMd(job.model)}\`) — ${job.turns}轮 / ${formatDurationShort(job.durationSeconds)}${hint} · [流](${cmdUri("ligong.watchTask", job.taskId)}) · [Trace](${cmdUri("ligong.openProgress", job.progressFile)})\n`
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
  statusBar.command = "ligong.openStudio";
  context.subscriptions.push(statusBar);

  const { stateFile, runsDir, modelsCacheFile } = resolvePaths();
  let focusedStreamTaskId = null;
  let lastSnapshot = readSnapshot();
  let lastBarText = "";
  let lastBarTone = "";
  let lastTooltipSig = "";
  let pollTimer = null;
  let currentPollMs = POLL_IDLE_MS;
  let debounceTimer = null;
  let backgroundModelSyncDone = false;

  const webviews = new Set();
  let standalonePanel = null;

  function postToWebviews(payload) {
    for (const wv of webviews) {
      try {
        wv.postMessage(payload);
      } catch {
        // ignore disposed webviews
      }
    }
  }

  async function syncQoderModelsInBackground(notifyWebview = false) {
    try {
      const { parsed } = await runLigongCli(["models"]);
      if (parsed && Array.isArray(parsed.models) && parsed.models.length > 0) {
        saveModelsCache(modelsCacheFile, parsed.models);
        render();
        if (notifyWebview) {
          postToWebviews({ type: "modelsRefreshed", ok: true, count: parsed.models.length });
        }
        return;
      }
      if (notifyWebview) {
        postToWebviews({ type: "modelsRefreshed", ok: false, error: "未读取到新模型" });
      }
    } catch (err) {
      if (notifyWebview) {
        postToWebviews({ type: "modelsRefreshed", ok: false, error: err.message });
      }
    }
  }

  function maybeAutoRefreshModelsOnce() {
    if (backgroundModelSyncDone) return;
    backgroundModelSyncDone = true;
    try {
      if (fs.existsSync(modelsCacheFile)) {
        const ageMs = Date.now() - fs.statSync(modelsCacheFile).mtimeMs;
        if (ageMs < 24 * 3600 * 1000) return;
      }
    } catch {
      // proceed to sync
    }
    syncQoderModelsInBackground(false);
  }

  async function executeWorktreeOpDirect(kind, taskId) {
    const opKey = `${kind}:${taskId}`;
    try {
      const args = kind === "merge" ? ["merge", taskId] : ["clean", taskId, "--force"];
      const { parsed } = await runLigongCli(args);
      render();
      const message = kind === "merge"
        ? `✅ 已合并 ${taskId}${parsed && parsed.merged_commit ? ` (${String(parsed.merged_commit).slice(0, 7)})` : ""}`
        : `🧹 已清理 ${taskId} 隔离目录`;
      postToWebviews({ type: "opDone", ok: true, opKey, message });
    } catch (err) {
      render();
      postToWebviews({
        type: "opDone",
        ok: false,
        opKey,
        message: `${kind === "merge" ? "合并" : "清理"}失败: ${err.message}`,
      });
    }
  }

  function handleWebviewMessage(msg) {
    if (!msg || typeof msg !== "object") return;
    switch (msg.type) {
      case "ready":
        maybeAutoRefreshModelsOnce();
        postToWebviews({ type: "snapshot", snapshot: readSnapshot({ streamTaskId: focusedStreamTaskId }) });
        break;
      case "toggleMode":
        vscode.commands.executeCommand("ligong.toggleMode");
        break;
      case "setPreferences": {
        const prefs = writeWorkerPreferences(stateFile, msg.patch || {});
        render();
        vscode.window.setStatusBarMessage(
          `⚙️ 力工默认引擎已切至: ${prefs.activeModel} (${prefs.defaultBackend} · ${prefs.activeEffort})`,
          3500
        );
        break;
      }
      case "refreshModels":
        syncQoderModelsInBackground(true);
        break;
      case "selectStreamTask":
        focusedStreamTaskId = msg.taskId || null;
        render();
        break;
      case "openProgress":
        vscode.commands.executeCommand("ligong.openProgress", msg.filePath);
        break;
      case "mergeJobDirect":
        if (msg.taskId) executeWorktreeOpDirect("merge", msg.taskId);
        break;
      case "cleanJobDirect":
        if (msg.taskId) executeWorktreeOpDirect("clean", msg.taskId);
        break;
      case "stopJobDirect": {
        if (!msg.taskId) break;
        const opKey = `stop:${msg.taskId}`;
        const res = requestGracefulStop(runsDir, msg.taskId);
        render();
        postToWebviews({
          type: "opDone",
          ok: res.ok,
          opKey,
          message: res.ok
            ? (res.alreadyDone ? `✅ ${msg.taskId} 刚刚已完成` : `🛑 已通知 ${msg.taskId} 优雅收工（已写代码完整保留）`)
            : `收工请求失败: ${res.error}`,
        });
        break;
      }
      default:
        break;
    }
  }

  const studioProvider = {
    resolveWebviewView(webviewView) {
      const wv = webviewView.webview;
      wv.options = { enableScripts: true };
      wv.html = buildStudioHtml(makeNonce());
      webviews.add(wv);
      wv.onDidReceiveMessage(handleWebviewMessage);
      webviewView.onDidDispose(() => webviews.delete(wv));
      maybeAutoRefreshModelsOnce();
      wv.postMessage({ type: "snapshot", snapshot: lastSnapshot });
    },
  };
  context.subscriptions.push(
    vscode.window.registerWebviewViewProvider("ligong.studioView", studioProvider, {
      webviewOptions: { retainContextWhenHidden: true },
    })
  );

  function scheduleAdaptivePoll(hasActiveWork) {
    const targetMs = hasActiveWork ? POLL_ACTIVE_MS : POLL_IDLE_MS;
    if (pollTimer && targetMs === currentPollMs) return;
    if (pollTimer) clearInterval(pollTimer);
    currentPollMs = targetMs;
    pollTimer = setInterval(render, currentPollMs);
  }

  function render() {
    lastSnapshot = readSnapshot({ streamTaskId: focusedStreamTaskId });
    const showToday = vscode.workspace
      .getConfiguration("ligong")
      .get("showTodaySavingsInStatusBar", true);
    const pres = formatStatusBarPresentation(lastSnapshot, showToday);

    if (pres.text !== lastBarText) {
      statusBar.text = pres.text;
      lastBarText = pres.text;
    }
    if (pres.tone !== lastBarTone) {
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
    postToWebviews({ type: "snapshot", snapshot: lastSnapshot });
    scheduleAdaptivePoll(lastSnapshot.activeJobs.length > 0);
  }

  function requestRefreshDebounced() {
    if (debounceTimer) clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => {
      debounceTimer = null;
      render();
    }, WATCH_DEBOUNCE_MS);
  }

  for (const watchDir of [path.dirname(stateFile), path.join(runsDir, ".active")]) {
    try {
      fs.mkdirSync(watchDir, { recursive: true, mode: 0o700 });
      const watcher = fs.watch(watchDir, { persistent: false }, requestRefreshDebounced);
      context.subscriptions.push({ dispose: () => watcher.close() });
    } catch {
      // Polling fallback covers everything
    }
  }

  scheduleAdaptivePoll(false);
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
      render();
      vscode.window.showErrorMessage(`Ligong 切换模式失败: ${err.message}`);
    }
  }

  async function revealStudio(options = {}) {
    if (options.focusTaskId) {
      focusedStreamTaskId = options.focusTaskId;
    }
    let focusedSidebar = false;
    try {
      await vscode.commands.executeCommand("ligong.studioView.focus");
      focusedSidebar = true;
    } catch {
      focusedSidebar = false;
    }

    if (!focusedSidebar) {
      if (standalonePanel) {
        standalonePanel.reveal(vscode.ViewColumn.Beside);
      } else {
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
      }
    }

    render();
    if (options.focusTaskId) {
      setTimeout(() => postToWebviews({ type: "focusTask", taskId: options.focusTaskId }), 80);
    }
    if (options.expandStats) {
      setTimeout(() => postToWebviews({ type: "expandStats" }), 80);
    }
  }

  context.subscriptions.push(
    vscode.commands.registerCommand("ligong.openStudio", async (arg) => {
      if (typeof arg === "string" && arg) {
        await revealStudio({ focusTaskId: arg });
      } else if (arg && typeof arg === "object") {
        await revealStudio(arg);
      } else {
        await revealStudio();
      }
    }),
    vscode.commands.registerCommand("ligong.turnOn", () => setMode(true)),
    vscode.commands.registerCommand("ligong.turnOff", () => setMode(false)),
    vscode.commands.registerCommand("ligong.toggleMode", () => {
      const snap = readSnapshot({ streamTaskId: focusedStreamTaskId });
      return setMode(!snap.enabled);
    }),
    vscode.commands.registerCommand("ligong.switchModel", async () => {
      const snap = readSnapshot({ streamTaskId: focusedStreamTaskId });
      const items = [];
      for (const m of snap.catalogs.qoderModels) {
        const isCurrent = snap.prefs.defaultBackend === "qoder" && snap.prefs.qoderModel === m.id;
        items.push({
          label: `${isCurrent ? "$(check) " : "$(zap) "}${m.id}`,
          description: m.label.includes("·") ? m.label.split("·").slice(1).join("·").trim() : "Qoder Worker",
          backend: "qoder",
          model: m.id,
        });
      }
      for (const m of snap.catalogs.codexModels) {
        const isCurrent = snap.prefs.defaultBackend === "codex" && snap.prefs.codexModel === m.id;
        items.push({
          label: `${isCurrent ? "$(check) " : "$(hubot) "}${m.id || "Codex 默认配置"}`,
          description: "Codex Worker",
          backend: "codex",
          model: m.id,
        });
      }
      const pickedModel = await vscode.window.showQuickPick(items, {
        title: "⚙️ 切换 Ligong 默认力工模型 (秒级生效，无需终端)",
        placeHolder: `当前：${snap.prefs.activeModel} (${snap.prefs.defaultBackend} · ${snap.prefs.activeEffort})`,
      });
      if (!pickedModel) return;

      const curEff = pickedModel.backend === "codex" ? snap.prefs.codexEffort : snap.prefs.qoderEffort;
      const effItems = EFFORT_OPTIONS.map((e) => ({
        label: `${e.id === curEff ? "$(check) " : ""}${e.id}`,
        description: e.id === "max" ? "满血深度思考 (默认推荐)" : "推理强度",
        effort: e.id,
      }));
      const pickedEffort = await vscode.window.showQuickPick(effItems, {
        title: `🧠 选择 ${pickedModel.model || "Codex"} 的默认推理强度`,
      });
      const patch = {
        backend: pickedModel.backend,
        model: pickedModel.model,
      };
      if (pickedEffort) patch.effort = pickedEffort.effort;
      const nextPrefs = writeWorkerPreferences(stateFile, patch);
      render();
      vscode.window.setStatusBarMessage(
        `✅ 力工默认模型已切至 ${nextPrefs.activeModel} (${nextPrefs.activeEffort})`,
        4000
      );
    }),
    vscode.commands.registerCommand("ligong.openProgress", async (filePath) => {
      let target = filePath;
      if (!target) {
        const snap = readSnapshot({ streamTaskId: focusedStreamTaskId });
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
    // Zero-terminal live stream inspector inside Studio!
    vscode.commands.registerCommand("ligong.watchTask", async (taskId) => {
      const snap = readSnapshot({ streamTaskId: focusedStreamTaskId });
      const fallback = (snap.activeJobs[0] || snap.recentJobs[0] || {}).taskId || null;
      await revealStudio({ focusTaskId: taskId || fallback });
    }),
    vscode.commands.registerCommand("ligong.watchTerminal", async (taskId) => {
      // Redirect legacy command to the in-app Studio Live Stream Drawer (zero terminal!)
      await vscode.commands.executeCommand("ligong.watchTask", taskId);
    }),
    // Zero-terminal inline stats telemetry view inside Studio!
    vscode.commands.registerCommand("ligong.showStats", async () => {
      await revealStudio({ expandStats: true });
    }),
    vscode.commands.registerCommand("ligong.mergeJob", async (taskId) => {
      if (!taskId) return;
      const choice = await vscode.window.showInformationMessage(
        `合并任务 ${taskId} 的隔离分支回主仓库并清理 worktree？`,
        { modal: false },
        "合并 (Merge)"
      );
      if (choice !== "合并 (Merge)") return;
      await executeWorktreeOpDirect("merge", taskId);
    }),
    vscode.commands.registerCommand("ligong.cleanJob", async (taskId) => {
      if (!taskId) return;
      const choice = await vscode.window.showWarningMessage(
        `强制清理任务 ${taskId} 的隔离 worktree 与临时分支（未合并改动将丢弃）？`,
        "确认清理"
      );
      if (choice !== "确认清理") return;
      await executeWorktreeOpDirect("clean", taskId);
    }),
    vscode.commands.registerCommand("ligong.stopJob", async (taskId) => {
      if (!taskId) return;
      const choice = await vscode.window.showInformationMessage(
        `通知力工 ${taskId} 优雅收工（保留全部已写好的代码与 git_diff 并交回主脑）？`,
        { modal: false },
        "确认收工"
      );
      if (choice !== "确认收工") return;
      const res = requestGracefulStop(runsDir, taskId);
      render();
      if (res.ok) {
        vscode.window.setStatusBarMessage(`🛑 已通知 ${taskId} 优雅收工（代码完整保留）`, 4000);
      } else {
        vscode.window.showErrorMessage(`停止 ${taskId} 失败: ${res.error}`);
      }
    }),
    vscode.commands.registerCommand("ligong.quickMenu", async () => {
      const snap = readSnapshot({ streamTaskId: focusedStreamTaskId });
      const items = [
        {
          label: "$(broadcast) 打开「力工工坊」可视化面板",
          description: `${snap.rank.badge} ${snap.rank.title} Lv.${snap.rank.level}`,
          run: () => vscode.commands.executeCommand("ligong.openStudio"),
        },
        {
          label: "$(settings-gear) 切换力工默认模型与推理强度",
          description: `当前：${snap.prefs.activeModel} (${snap.prefs.defaultBackend} · ${snap.prefs.activeEffort})`,
          run: () => vscode.commands.executeCommand("ligong.switchModel"),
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
          label: "$(graph) 查看各模型账单与分担详单 (内嵌面板)",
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
