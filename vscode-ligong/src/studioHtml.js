"use strict";

function buildStudioHtml(nonce) {
  return `<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-${nonce}';" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Ligong 力工工坊</title>
<style>
  :root {
    --card-bg: color-mix(in srgb, var(--vscode-editor-background) 88%, var(--vscode-sideBar-background) 12%);
    --card-border: color-mix(in srgb, var(--vscode-panel-border, #3f3f46) 65%, transparent);
    --input-bg: color-mix(in srgb, var(--vscode-input-background, #18181b) 90%, transparent);
    --emerald: #10b981;
    --emerald-soft: rgba(16, 185, 129, 0.14);
    --amber: #f59e0b;
    --sky: #38bdf8;
    --danger: #f87171;
    --muted: var(--vscode-descriptionForeground, #9ca3af);
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: var(--vscode-font-family, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif);
    font-size: 12.5px;
    color: var(--vscode-foreground);
    background: transparent;
    padding: 12px;
    user-select: none;
    overflow-x: hidden;
  }
  .stack { display: flex; flex-direction: column; gap: 11px; max-width: 560px; margin: 0 auto; }

  /* Floating In-App Toast */
  .toast {
    position: fixed; top: 10px; left: 50%; transform: translateX(-50%) translateY(-16px);
    z-index: 99; opacity: 0; pointer-events: none;
    padding: 6px 13px; border-radius: 999px; font-size: 11.5px; font-weight: 600;
    background: rgba(15, 23, 42, 0.94); color: #34d399;
    border: 1px solid rgba(16, 185, 129, 0.5);
    box-shadow: 0 6px 20px rgba(0, 0, 0, 0.35);
    transition: all 0.22s cubic-bezier(.22,1,.36,1);
    max-width: 92%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .toast.show { opacity: 1; transform: translateX(-50%) translateY(0); }
  .toast.err { color: var(--danger); border-color: rgba(248, 113, 113, 0.5); }

  .card {
    background: var(--card-bg);
    border: 1px solid var(--card-border);
    border-radius: 12px;
    padding: 12px 13px;
    transition: border-color 0.2s ease;
  }

  /* 1. Electronic ID Badge + Mode Switch */
  .badge-header {
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
  }
  .brand { display: flex; align-items: center; gap: 9px; min-width: 0; }
  .avatar-ring {
    width: 36px; height: 36px; border-radius: 10px;
    display: grid; place-items: center; font-size: 19px;
    background: linear-gradient(135deg, rgba(16,185,129,0.22), rgba(56,189,248,0.18));
    border: 1px solid rgba(16,185,129,0.38);
    flex-shrink: 0;
  }
  .brand-title { font-weight: 700; font-size: 13.5px; display: flex; align-items: center; gap: 6px; }
  .lvl-pill {
    font-size: 10px; font-weight: 700; padding: 1px 6px; border-radius: 999px;
    background: var(--emerald-soft); color: var(--emerald); border: 1px solid rgba(16,185,129,0.35);
  }
  .brand-motto { font-size: 11px; color: var(--muted); margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

  .switch-btn {
    cursor: pointer; border: 1px solid rgba(16,185,129,0.45);
    background: rgba(16,185,129,0.15); color: #34d399;
    border-radius: 999px; padding: 5px 11px; font-size: 11.5px; font-weight: 600;
    display: inline-flex; align-items: center; gap: 5px; flex-shrink: 0;
    transition: all 0.18s ease;
  }
  .switch-btn:hover { transform: translateY(-1px); filter: brightness(1.1); }
  .switch-btn.off {
    border-color: var(--card-border);
    background: rgba(148,163,184,0.12);
    color: var(--muted);
  }
  .dot { width: 7px; height: 7px; border-radius: 50%; background: #10b981; box-shadow: 0 0 7px #10b981; }
  .switch-btn.off .dot { background: #94a3b8; box-shadow: none; }

  /* XP Bar */
  .xp-wrap { margin-top: 10px; }
  .xp-labels { display: flex; justify-content: space-between; font-size: 10.5px; color: var(--muted); margin-bottom: 4px; }
  .xp-track { height: 6px; border-radius: 999px; background: rgba(148,163,184,0.16); overflow: hidden; }
  .xp-fill {
    height: 100%; border-radius: 999px;
    background: linear-gradient(90deg, #10b981, #38bdf8);
    transition: width 0.5s cubic-bezier(.22,1,.36,1);
  }

  /* Engine & Model Direct Switcher */
  .engine-deck {
    margin-top: 11px; padding-top: 10px;
    border-top: 1px solid var(--card-border);
    display: flex; flex-direction: column; gap: 7px;
  }
  .engine-top {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
  }
  .seg-group {
    display: inline-flex; padding: 2px; border-radius: 8px;
    background: rgba(148,163,184,0.10); border: 1px solid var(--card-border);
  }
  .seg-btn {
    cursor: pointer; border: none; background: transparent;
    color: var(--muted); font-size: 11px; font-weight: 600;
    padding: 3px 9px; border-radius: 6px; transition: all 0.15s ease;
  }
  .seg-btn.active {
    background: rgba(16,185,129,0.20); color: #34d399;
    box-shadow: 0 1px 4px rgba(0,0,0,0.18);
  }
  .saved-badge {
    font-size: 10.5px; color: #34d399; font-weight: 600; opacity: 0;
    transition: opacity 0.2s ease;
  }
  .saved-badge.visible { opacity: 1; }

  .model-row { display: flex; align-items: center; gap: 6px; }
  .select-ctrl, .text-ctrl {
    flex: 1; min-width: 0;
    background: var(--input-bg);
    color: var(--vscode-input-foreground, var(--vscode-foreground));
    border: 1px solid var(--card-border);
    border-radius: 7px; padding: 5px 8px; font-size: 11.5px; font-weight: 600;
    outline: none;
  }
  .select-ctrl:focus, .text-ctrl:focus { border-color: #38bdf8; }
  .icon-btn {
    cursor: pointer; width: 27px; height: 27px; border-radius: 7px;
    border: 1px solid var(--card-border); background: rgba(148,163,184,0.08);
    color: var(--muted); display: grid; place-items: center; font-size: 12.5px;
    flex-shrink: 0; transition: all 0.18s ease;
  }
  .icon-btn:hover { color: #38bdf8; border-color: #38bdf8; }
  .icon-btn.spinning { animation: spin 0.8s linear infinite; color: #38bdf8; }
  @keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }

  .effort-row {
    display: flex; align-items: center; justify-content: space-between; gap: 6px;
  }
  .effort-lbl { font-size: 10.5px; color: var(--muted); flex-shrink: 0; }
  .effort-pills { display: flex; gap: 4px; flex-wrap: wrap; justify-content: flex-end; }
  .eff-pill {
    cursor: pointer; border: 1px solid var(--card-border);
    background: rgba(148,163,184,0.07); color: var(--muted);
    border-radius: 6px; padding: 2px 7px; font-size: 10.5px; font-weight: 600;
    font-family: var(--vscode-editor-font-family, monospace);
    transition: all 0.14s ease;
  }
  .eff-pill:hover { border-color: rgba(56,189,248,0.5); color: var(--vscode-foreground); }
  .eff-pill.active {
    border-color: rgba(56,189,248,0.65);
    background: rgba(56,189,248,0.16);
    color: #38bdf8;
  }

  /* 2. Micro-Workshop Theater */
  .section-head {
    display: flex; align-items: center; justify-content: space-between;
    margin-bottom: 9px; font-size: 11.5px; font-weight: 600; color: var(--muted);
  }
  .link-pill {
    cursor: pointer; color: #38bdf8; font-size: 11px; font-weight: 600;
    padding: 2px 7px; border-radius: 6px; background: rgba(56,189,248,0.10);
    border: 1px solid rgba(56,189,248,0.25); transition: all 0.15s ease;
  }
  .link-pill:hover { background: rgba(56,189,248,0.20); }
  .status-tag { font-size: 11px; font-weight: 600; color: var(--emerald); }
  .status-tag.working { color: var(--amber); }
  .status-tag.off { color: var(--muted); }

  .desks-grid {
    display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px;
  }
  .desk {
    position: relative; border-radius: 10px; padding: 9px 10px;
    border: 1px dashed var(--card-border); background: rgba(148, 163, 184, 0.04);
    min-height: 78px; display: flex; flex-direction: column; justify-content: space-between;
    transition: all 0.2s ease;
  }
  .desk.busy {
    cursor: pointer; border-style: solid; border-color: rgba(16, 185, 129, 0.48);
    background: linear-gradient(180deg, rgba(16,185,129,0.10), rgba(14,165,233,0.05));
    box-shadow: 0 2px 10px rgba(16, 185, 129, 0.08);
  }
  .desk.busy.watching { border-color: #38bdf8; box-shadow: 0 0 0 1px rgba(56,189,248,0.35); }
  .desk.busy:hover { border-color: #34d399; transform: translateY(-1px); }

  .desk-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
  .bot-face {
    width: 28px; height: 24px; border-radius: 6px;
    background: rgba(148,163,184,0.16); border: 1px solid var(--card-border);
    display: flex; align-items: center; justify-content: center; gap: 4px; flex-shrink: 0;
  }
  .eye { width: 4px; height: 4px; border-radius: 50%; background: var(--muted); }
  .desk.busy .bot-face {
    background: rgba(16,185,129,0.2); border-color: #10b981;
    animation: bob 0.9s ease-in-out infinite alternate;
  }
  .desk.busy .eye { background: #34d399; box-shadow: 0 0 5px #34d399; animation: blink 3.2s infinite; }

  .sleep-z { font-size: 10px; color: var(--muted); opacity: 0.75; animation: floatZ 2.4s ease-in-out infinite; }
  .spark { font-size: 11px; animation: pulseSpark 0.8s ease-in-out infinite alternate; }
  .desk-name { font-size: 11.5px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; flex: 1; }
  .desk-meta { font-size: 10.5px; color: var(--muted); flex-shrink: 0; font-variant-numeric: tabular-nums; }
  .bubble {
    margin-top: 6px; font-size: 10.5px; line-height: 1.35;
    color: var(--vscode-foreground); opacity: 0.88;
    background: rgba(0,0,0,0.16); border-radius: 6px; padding: 4px 6px;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .desk.idle .bubble { color: var(--muted); background: transparent; padding: 2px 0 0 0; opacity: 0.7; }

  @keyframes bob { from { transform: translateY(0px); } to { transform: translateY(-2px); } }
  @keyframes pulseSpark { from { transform: scale(0.92); opacity: 0.75; } to { transform: scale(1.12); opacity: 1; } }
  @keyframes floatZ { 0%,100% { transform: translateY(0); opacity: 0.45; } 50% { transform: translateY(-3px); opacity: 0.9; } }
  @keyframes blink { 0%,92%,100% { transform: scaleY(1); } 96% { transform: scaleY(0.15); } }

  /* In-App Live Stream Inspector (Zero Terminal!) */
  .live-drawer {
    margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--card-border);
    display: flex; flex-direction: column; gap: 7px;
  }
  .live-toolbar {
    display: flex; align-items: center; justify-content: space-between; gap: 6px; flex-wrap: wrap;
  }
  .stream-feed {
    max-height: 230px; overflow-y: auto; display: flex; flex-direction: column; gap: 5px;
    padding-right: 3px; user-select: text;
  }
  .ev-item {
    padding: 6px 8px; border-radius: 7px; font-size: 11px; line-height: 1.4;
    background: rgba(0,0,0,0.16); border-left: 2.5px solid rgba(148,163,184,0.4);
  }
  .ev-item.thought { border-left-color: #a78bfa; }
  .ev-item.tool { border-left-color: #38bdf8; }
  .ev-item.done { border-left-color: #10b981; background: rgba(16,185,129,0.08); }
  .ev-head {
    display: flex; justify-content: space-between; font-size: 10px; color: var(--muted);
    margin-bottom: 3px; font-variant-numeric: tabular-nums;
  }
  .ev-thought { color: var(--vscode-foreground); opacity: 0.92; word-break: break-word; }
  .ev-tools { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 3px; }
  .tool-chip {
    font-family: var(--vscode-editor-font-family, monospace);
    font-size: 10px; padding: 1px 6px; border-radius: 4px;
    background: rgba(56,189,248,0.13); color: #7dd3fc;
    max-width: 100%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }

  /* 3. KPI Metrics + 7-Day Mini Bar Chart + Inline Model Breakdown */
  .kpi-row { display: grid; grid-template-columns: repeat(3, 1fr); gap: 7px; margin-bottom: 10px; }
  .kpi {
    background: rgba(148,163,184,0.06); border: 1px solid var(--card-border);
    border-radius: 8px; padding: 7px 8px; text-align: center;
  }
  .kpi-val { font-size: 14px; font-weight: 700; color: var(--vscode-foreground); font-variant-numeric: tabular-nums; }
  .kpi-val.accent { color: #34d399; }
  .kpi-lbl { font-size: 10px; color: var(--muted); margin-top: 2px; }

  .bars {
    display: grid; grid-template-columns: repeat(7, 1fr); gap: 5px;
    align-items: end; height: 50px; padding-top: 6px;
  }
  .bar-col { display: flex; flex-direction: column; align-items: center; gap: 4px; height: 100%; justify-content: flex-end; }
  .bar-fill {
    width: 100%; max-width: 22px; min-height: 3px; border-radius: 4px 4px 2px 2px;
    background: linear-gradient(180deg, #34d399, rgba(14,165,233,0.55));
    transition: height 0.35s ease;
  }
  .bar-col.zero .bar-fill { background: rgba(148,163,184,0.18); }
  .bar-lbl { font-size: 9.5px; color: var(--muted); font-variant-numeric: tabular-nums; }

  .stats-drawer {
    margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--card-border);
    display: flex; flex-direction: column; gap: 8px;
  }
  .stats-summary-line {
    font-size: 10.5px; color: var(--muted); display: flex; justify-content: space-between; flex-wrap: wrap; gap: 4px;
  }
  .model-stat-row { display: flex; flex-direction: column; gap: 3px; }
  .model-stat-top { display: flex; justify-content: space-between; font-size: 11px; }
  .model-stat-name { font-weight: 600; color: var(--vscode-foreground); }
  .model-stat-nums { color: var(--muted); font-variant-numeric: tabular-nums; font-size: 10.5px; }
  .model-bar-track { height: 5px; border-radius: 999px; background: rgba(148,163,184,0.14); overflow: hidden; }
  .model-bar-fill { height: 100%; border-radius: 999px; background: linear-gradient(90deg, #34d399, #38bdf8); }

  /* 4. Lists & Action Buttons */
  .job-list { display: flex; flex-direction: column; gap: 6px; }
  .job-row {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
    padding: 6px 8px; border-radius: 8px;
    background: rgba(148,163,184,0.05); border: 1px solid var(--card-border);
  }
  .job-main { min-width: 0; flex: 1; cursor: pointer; }
  .job-main:hover .job-title { color: #38bdf8; }
  .job-title { font-size: 11.5px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .job-sub { font-size: 10.5px; color: var(--muted); margin-top: 1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

  .btn-group { display: flex; gap: 4px; flex-shrink: 0; }
  .mini-btn {
    cursor: pointer; border: 1px solid var(--card-border);
    background: rgba(148,163,184,0.1); color: var(--vscode-foreground);
    border-radius: 6px; padding: 3px 7px; font-size: 10.5px; font-weight: 500;
    transition: all 0.14s ease;
  }
  .mini-btn:hover { border-color: #38bdf8; color: #38bdf8; }
  .mini-btn.primary { border-color: rgba(16,185,129,0.45); background: rgba(16,185,129,0.14); color: #34d399; }
  .mini-btn.confirm { border-color: var(--amber); background: rgba(245,158,11,0.18); color: var(--amber); font-weight: 700; }
  .mini-btn.danger:hover { border-color: var(--danger); color: var(--danger); }
  .mini-btn:disabled { opacity: 0.5; cursor: wait; }

  .hidden { display: none !important; }
</style>
</head>
<body>
  <div class="toast" id="toastBar"></div>

  <div class="stack">
    <!-- 1. Electronic Worker Badge + Instant Model & Effort Switcher -->
    <div class="card">
      <div class="badge-header">
        <div class="brand">
          <div class="avatar-ring" id="rankBadge">🌱</div>
          <div style="min-width:0">
            <div class="brand-title">
              <span id="rankTitle">实习小工</span>
              <span class="lvl-pill" id="rankLvl">Lv.1</span>
            </div>
            <div class="brand-motto" id="rankMotto">刚领安全帽，随时准备接单</div>
          </div>
        </div>
        <button class="switch-btn" id="toggleBtn" title="切换全局 Ligong 自动委派开关">
          <span class="dot"></span>
          <span id="toggleText">上工 ON</span>
        </button>
      </div>
      <div class="xp-wrap">
        <div class="xp-labels">
          <span id="xpLeft">累计替主脑挡下 0 tok</span>
          <span id="xpRight">下一阶：熟练砖侠</span>
        </div>
        <div class="xp-track"><div class="xp-fill" id="xpFill" style="width:4%"></div></div>
      </div>

      <!-- Direct Engine / Model / Reasoning Effort Switcher -->
      <div class="engine-deck">
        <div class="engine-top">
          <div style="display:flex;align-items:center;gap:7px">
            <span style="font-size:11px;font-weight:600;color:var(--muted)">⚙️ 力工引擎</span>
            <div class="seg-group" id="backendSwitch">
              <button class="seg-btn active" data-backend="qoder">⚡ Qoder</button>
              <button class="seg-btn" data-backend="codex">🤖 Codex</button>
            </div>
          </div>
          <span class="saved-badge" id="savedBadge">✓ 已秒切生效</span>
        </div>

        <div class="model-row">
          <select class="select-ctrl" id="modelSelect" title="选择派单给力工时默认使用的模型"></select>
          <button class="icon-btn" id="refreshModelsBtn" title="后台同步本机最新可用模型列表">↻</button>
        </div>

        <div class="model-row hidden" id="customModelRow">
          <input class="text-ctrl" id="customModelInput" placeholder="输入模型 ID（如 Qwen4-Max）回车保存" />
          <button class="mini-btn primary" id="saveCustomModelBtn">保存</button>
        </div>

        <div class="effort-row">
          <span class="effort-lbl">🧠 推理强度</span>
          <div class="effort-pills" id="effortPills"></div>
        </div>
      </div>
    </div>

    <!-- 2. Micro-Workshop 4 Desks + Zero-Terminal Live Stream Drawer -->
    <div class="card">
      <div class="section-head">
        <span>🏗️ 微缩力工工坊 (4 工位)</span>
        <span class="status-tag" id="workshopStatus">⚡ 待命喝茶中</span>
      </div>
      <div class="desks-grid" id="desksGrid"></div>

      <!-- In-App Live Stream Drawer (replaces clunky terminal watch!) -->
      <div class="live-drawer hidden" id="liveDrawer">
        <div class="live-toolbar">
          <select class="select-ctrl" id="streamTaskSelect" style="max-width:205px;padding:3px 6px;font-size:11px"></select>
          <div class="seg-group" id="streamFilterGroup">
            <button class="seg-btn active" data-filter="all">全部</button>
            <button class="seg-btn" data-filter="thought">💭思考</button>
            <button class="seg-btn" data-filter="tool">🔧工具</button>
          </div>
          <div class="btn-group">
            <button class="mini-btn danger hidden" id="stopStreamTaskBtn" title="优雅停机：保留已写好的全部代码并立即交回主脑">🛑 收工</button>
            <button class="mini-btn" id="openStreamTraceBtn" title="在编辑器标签页打开完整 Markdown Trace">📄 Trace</button>
            <button class="mini-btn" id="closeStreamBtn" title="收起实时流">✕</button>
          </div>
        </div>
        <div class="stream-feed" id="streamFeed"></div>
      </div>
    </div>

    <!-- 3. Pending Worktrees (shown only when present, inline 2-click confirm) -->
    <div class="card hidden" id="wtCard">
      <div class="section-head">
        <span>🌿 待收口隔离分支</span>
        <span id="wtCount">0</span>
      </div>
      <div class="job-list" id="wtList"></div>
    </div>

    <!-- 4. Stats & 7-Day Chart + Expandable Per-Model Telemetry -->
    <div class="card">
      <div class="section-head">
        <span>📊 搬砖账本 (近 7 日活跃度)</span>
        <button class="link-pill" id="toggleStatsBtn">📊 模型详单 ▾</button>
      </div>
      <div class="kpi-row">
        <div class="kpi">
          <div class="kpi-val accent" id="kpiTodayTok">0</div>
          <div class="kpi-lbl">今日分担</div>
        </div>
        <div class="kpi">
          <div class="kpi-val" id="kpiTodayTasks">0 单</div>
          <div class="kpi-lbl" id="kpiTodayTurns">今日 0 轮</div>
        </div>
        <div class="kpi">
          <div class="kpi-val" id="kpiAllTasks">0 单</div>
          <div class="kpi-lbl" id="kpiAllTurns">累计 0 轮</div>
        </div>
      </div>
      <div class="bars" id="barsChart"></div>

      <!-- Inline Telemetry Breakdown (replaces terminal stats!) -->
      <div class="stats-drawer hidden" id="statsDrawer">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <span style="font-size:11px;font-weight:600;color:var(--muted)">各模型分担明细</span>
          <div class="seg-group" id="statsRangeGroup">
            <button class="seg-btn active" data-range="days7">近 7 天</button>
            <button class="seg-btn" data-range="days30">近 30 天</button>
            <button class="seg-btn" data-range="allTime">全部</button>
          </div>
        </div>
        <div class="stats-summary-line" id="statsSummaryLine"></div>
        <div style="display:flex;flex-direction:column;gap:7px" id="modelBreakdownList"></div>
      </div>
    </div>

    <!-- 5. Recent Completed Tasks -->
    <div class="card">
      <div class="section-head">
        <span>🕒 最近交工记录</span>
        <button class="link-pill" id="watchLatestBtn">📡 实时思考流</button>
      </div>
      <div class="job-list" id="recentList"></div>
    </div>
  </div>

<script nonce="${nonce}">
  const vscode = acquireVsCodeApi();
  let currentSnap = null;
  let lastCatalogSig = '';
  let lastStreamSelectSig = '';
  let lastStreamRenderSig = '';
  let streamOpen = false;
  let selectedStreamTaskId = '';
  let streamFilter = 'all';
  let statsExpanded = false;
  let statsRange = 'days7';
  let savedFlashTimer = null;
  let toastTimer = null;
  const pendingConfirms = new Map(); // key -> timeoutId
  const busyJobOps = new Set();

  function fmtTok(n) {
    n = Math.max(0, Math.round(Number(n) || 0));
    if (n >= 1e6) return (Math.round(n / 1e5) / 10).toFixed(1) + 'M';
    if (n >= 1e3) return (Math.round(n / 100) / 10).toFixed(1) + 'k';
    return String(n);
  }
  function fmtDur(s) {
    s = Math.max(0, Math.round(Number(s) || 0));
    if (s < 60) return s + 's';
    const m = Math.floor(s / 60), r = s % 60;
    if (m < 60) return r > 0 ? (m + 'm' + r + 's') : (m + 'm');
    return Math.floor(m / 60) + 'h' + (m % 60) + 'm';
  }
  function esc(s) {
    return String(s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  }

  function showToast(text, isErr) {
    const bar = document.getElementById('toastBar');
    bar.textContent = text;
    bar.classList.toggle('err', Boolean(isErr));
    bar.classList.add('show');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => bar.classList.remove('show'), 2800);
  }

  function flashSaved(label) {
    const el = document.getElementById('savedBadge');
    el.textContent = label || '✓ 已秒切生效';
    el.classList.add('visible');
    if (savedFlashTimer) clearTimeout(savedFlashTimer);
    savedFlashTimer = setTimeout(() => el.classList.remove('visible'), 2200);
  }

  // Optimistic mode switch (zero lag!)
  document.getElementById('toggleBtn').addEventListener('click', () => {
    if (currentSnap) {
      currentSnap.enabled = !currentSnap.enabled;
      renderHeaderAndDesks(currentSnap);
    }
    vscode.postMessage({ type: 'toggleMode' });
  });

  // Backend segmented toggle
  document.getElementById('backendSwitch').addEventListener('click', (e) => {
    const btn = e.target.closest('[data-backend]');
    if (!btn) return;
    const backend = btn.getAttribute('data-backend');
    vscode.postMessage({ type: 'setPreferences', patch: { backend } });
    flashSaved('✓ 已切至 ' + (backend === 'codex' ? 'Codex' : 'Qoder'));
  });

  // Model dropdown change
  const modelSelect = document.getElementById('modelSelect');
  const customRow = document.getElementById('customModelRow');
  const customInput = document.getElementById('customModelInput');

  modelSelect.addEventListener('change', () => {
    const val = modelSelect.value;
    if (val === '__custom__') {
      customRow.classList.remove('hidden');
      customInput.focus();
      return;
    }
    customRow.classList.add('hidden');
    vscode.postMessage({ type: 'setPreferences', patch: { model: val } });
    flashSaved('✓ ' + (val || '默认模型'));
  });

  function submitCustomModel() {
    const v = customInput.value.trim();
    if (!v) return;
    customRow.classList.add('hidden');
    customInput.value = '';
    vscode.postMessage({ type: 'setPreferences', patch: { model: v } });
    flashSaved('✓ ' + v);
  }
  document.getElementById('saveCustomModelBtn').addEventListener('click', submitCustomModel);
  customInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') submitCustomModel();
  });

  // Refresh live models silently in background (zero terminal!)
  const refreshBtn = document.getElementById('refreshModelsBtn');
  refreshBtn.addEventListener('click', () => {
    refreshBtn.classList.add('spinning');
    vscode.postMessage({ type: 'refreshModels' });
  });

  // Effort pills
  document.getElementById('effortPills').addEventListener('click', (e) => {
    const pill = e.target.closest('[data-effort]');
    if (!pill) return;
    const effort = pill.getAttribute('data-effort');
    vscode.postMessage({ type: 'setPreferences', patch: { effort } });
    flashSaved('✓ 强度: ' + effort);
  });

  // Stats inline breakdown drawer
  document.getElementById('toggleStatsBtn').addEventListener('click', () => {
    statsExpanded = !statsExpanded;
    document.getElementById('statsDrawer').classList.toggle('hidden', !statsExpanded);
    document.getElementById('toggleStatsBtn').textContent = statsExpanded ? '📊 收起详单 ▴' : '📊 模型详单 ▾';
    if (statsExpanded && currentSnap) renderStatsBreakdown(currentSnap);
  });

  document.getElementById('statsRangeGroup').addEventListener('click', (e) => {
    const btn = e.target.closest('[data-range]');
    if (!btn) return;
    statsRange = btn.getAttribute('data-range');
    document.querySelectorAll('#statsRangeGroup .seg-btn').forEach((b) =>
      b.classList.toggle('active', b.getAttribute('data-range') === statsRange)
    );
    if (currentSnap) renderStatsBreakdown(currentSnap);
  });

  // Live Stream Drawer controls
  function openStreamFor(taskId) {
    streamOpen = true;
    if (taskId) selectedStreamTaskId = taskId;
    document.getElementById('liveDrawer').classList.remove('hidden');
    vscode.postMessage({ type: 'selectStreamTask', taskId: selectedStreamTaskId });
    if (currentSnap) renderHeaderAndDesks(currentSnap);
  }

  document.getElementById('watchLatestBtn').addEventListener('click', () => {
    if (!currentSnap) return;
    const latest = (currentSnap.activeJobs && currentSnap.activeJobs[0])
      || (currentSnap.recentJobs && currentSnap.recentJobs[0]);
    if (!latest) {
      showToast('暂无可查看的任务事件流', false);
      return;
    }
    openStreamFor(latest.taskId);
  });

  document.getElementById('closeStreamBtn').addEventListener('click', () => {
    streamOpen = false;
    document.getElementById('liveDrawer').classList.add('hidden');
    if (currentSnap) renderHeaderAndDesks(currentSnap);
  });

  document.getElementById('streamTaskSelect').addEventListener('change', (e) => {
    selectedStreamTaskId = e.target.value;
    lastStreamRenderSig = '';
    vscode.postMessage({ type: 'selectStreamTask', taskId: selectedStreamTaskId });
  });

  document.getElementById('streamFilterGroup').addEventListener('click', (e) => {
    const btn = e.target.closest('[data-filter]');
    if (!btn) return;
    streamFilter = btn.getAttribute('data-filter');
    document.querySelectorAll('#streamFilterGroup .seg-btn').forEach((b) =>
      b.classList.toggle('active', b.getAttribute('data-filter') === streamFilter)
    );
    lastStreamRenderSig = '';
    if (currentSnap) renderLiveStream(currentSnap);
  });

  document.getElementById('openStreamTraceBtn').addEventListener('click', () => {
    if (!currentSnap) return;
    const all = [...(currentSnap.activeJobs || []), ...(currentSnap.recentJobs || [])];
    const target = all.find((j) => j.taskId === selectedStreamTaskId) || all[0];
    if (target && target.progressFile) {
      vscode.postMessage({ type: 'openProgress', filePath: target.progressFile });
    }
  });

  const stopStreamBtn = document.getElementById('stopStreamTaskBtn');
  stopStreamBtn.addEventListener('click', () => {
    if (!selectedStreamTaskId) return;
    const key = 'stop:' + selectedStreamTaskId;
    if (busyJobOps.has(key)) return;
    if (!pendingConfirms.has(key)) {
      stopStreamBtn.classList.add('confirm');
      stopStreamBtn.textContent = '确认收工?';
      const tid = setTimeout(() => {
        pendingConfirms.delete(key);
        stopStreamBtn.classList.remove('confirm');
        stopStreamBtn.textContent = '🛑 收工';
      }, 3200);
      pendingConfirms.set(key, tid);
      return;
    }
    clearTimeout(pendingConfirms.get(key));
    pendingConfirms.delete(key);
    busyJobOps.add(key);
    stopStreamBtn.disabled = true;
    stopStreamBtn.textContent = '收工中…';
    vscode.postMessage({ type: 'stopJobDirect', taskId: selectedStreamTaskId });
  });

  function renderEngineDeck(snap) {
    const prefs = snap.prefs || { defaultBackend: 'qoder', qoderModel: 'Qwen4-Max', qoderEffort: 'max', codexModel: '', codexEffort: 'high' };
    const isCodex = prefs.defaultBackend === 'codex';

    document.querySelectorAll('#backendSwitch .seg-btn').forEach((b) => {
      b.classList.toggle('active', b.getAttribute('data-backend') === prefs.defaultBackend);
    });

    const models = isCodex
      ? ((snap.catalogs && snap.catalogs.codexModels) || [{ id: '', label: '跟随 Codex 默认配置' }])
      : ((snap.catalogs && snap.catalogs.qoderModels) || [{ id: 'Qwen4-Max', label: 'Qwen4-Max' }]);
    const activeVal = isCodex ? (prefs.codexModel || '') : (prefs.qoderModel || 'Qwen4-Max');

    const catSig = prefs.defaultBackend + ':' + models.map((m) => m.id + '=' + m.label).join('|');
    if (catSig !== lastCatalogSig) {
      lastCatalogSig = catSig;
      modelSelect.innerHTML = models
        .map((m) => \`<option value="\${esc(m.id)}">\${esc(m.label)}</option>\`)
        .join('') + '<option value="__custom__">✏️ 自定义输入模型 ID…</option>';
    }
    if (document.activeElement !== modelSelect && modelSelect.value !== '__custom__') {
      modelSelect.value = activeVal;
    }

    const activeEffort = isCodex ? (prefs.codexEffort || 'high') : (prefs.qoderEffort || 'max');
    const effOpts = snap.effortOptions || [
      { id: 'max', label: 'max' },
      { id: 'xhigh', label: 'xhigh' },
      { id: 'high', label: 'high' },
      { id: 'medium', label: 'med' },
      { id: 'low', label: 'low' },
    ];
    document.getElementById('effortPills').innerHTML = effOpts.map((opt) => \`
      <button class="eff-pill \${activeEffort === opt.id ? 'active' : ''}" data-effort="\${esc(opt.id)}">\${esc(opt.label)}</button>
    \`).join('');
  }

  function renderHeaderAndDesks(snap) {
    document.getElementById('rankBadge').textContent = snap.rank.badge;
    document.getElementById('rankTitle').textContent = snap.rank.title;
    document.getElementById('rankLvl').textContent = 'Lv.' + snap.rank.level;
    document.getElementById('rankMotto').textContent = snap.rank.motto;

    const btn = document.getElementById('toggleBtn');
    const txt = document.getElementById('toggleText');
    btn.classList.toggle('off', !snap.enabled);
    txt.textContent = snap.enabled ? '上工 ON' : '摸鱼 OFF';

    document.getElementById('xpLeft').textContent = '累计分担 ~' + fmtTok(snap.allTimeStats.contextTokens) + ' tok';
    document.getElementById('xpRight').textContent = snap.rank.nextTitle
      ? ('距「' + snap.rank.nextTitle + '」' + snap.rank.progressPct + '%')
      : '已满级传说称号 🏆';
    document.getElementById('xpFill').style.width = snap.rank.progressPct + '%';

    const st = document.getElementById('workshopStatus');
    if (snap.activeJobs.length > 0) {
      st.className = 'status-tag working';
      st.textContent = '🔥 ' + snap.activeJobs.length + ' 路热火朝天搬砖中';
    } else if (!snap.enabled) {
      st.className = 'status-tag off';
      st.textContent = '☕ 全员休假 · 大脑直做';
    } else {
      st.className = 'status-tag';
      st.textContent = '⚡ 全员待命 · ' + (snap.prefs ? snap.prefs.activeModel : 'Qwen4-Max');
    }

    const grid = document.getElementById('desksGrid');
    const idleQuips = snap.enabled
      ? ['🍵 泡枸杞茶待命中…', '🧹 擦拭安全帽等活来…', '📐 磨快锤子准备接单…', '💤 养精蓄锐零消耗…']
      : ['🏖️ 放假摸鱼喝冰美式…', '🎮 主脑全速直做中…', '🛋️ 躺平休假不抢活…', '☕ 随叫随到休息中…'];

    const nowSec = Date.now() / 1000;
    let html = '';
    const slotCount = Math.max(4, Math.min(6, snap.activeJobs.length));
    for (let i = 0; i < slotCount; i++) {
      const job = snap.activeJobs[i];
      if (job) {
        const liveSec = Math.max(0, nowSec - (job.startedAt || nowSec));
        const modeIcon = job.readOnly ? '🔍' : '🔨';
        const isWatching = streamOpen && selectedStreamTaskId === job.taskId;
        html += \`
          <div class="desk busy \${isWatching ? 'watching' : ''}" data-watch-desk="\${esc(job.taskId)}" title="点击在内嵌面板展开实时思考流（零终端弹窗）">
            <div class="desk-top">
              <div class="bot-face"><span class="eye"></span><span class="eye"></span></div>
              <div class="desk-name">\${modeIcon} \${esc(job.label)}</div>
              <span class="spark">⚡</span>
            </div>
            <div class="bubble">\${esc(job.lastActivity)}</div>
            <div style="display:flex;justify-content:space-between;align-items:center;margin-top:5px;gap:4px">
              <span class="desk-meta" data-started="\${job.startedAt}">\${job.turns} 轮 · \${fmtDur(liveSec)}</span>
              <div class="btn-group">
                <span class="mini-btn primary" data-stream="\${esc(job.taskId)}" style="padding:1px 5px;font-size:9.5px" title="在内嵌抽屉查看实时思考流">📡 盯盘</span>
                <button class="mini-btn danger" data-stop-desk="\${esc(job.taskId)}" style="padding:1px 5px;font-size:9.5px" title="优雅收工：保留已写好的全部代码并立即交回主脑">🛑 收工</button>
              </div>
            </div>
          </div>\`;
      } else {
        html += \`
          <div class="desk idle">
            <div class="desk-top">
              <div class="bot-face"><span class="eye"></span><span class="eye"></span></div>
              <div class="desk-name" style="color:var(--muted)">#\${i + 1} 号工位</div>
              <span class="sleep-z">\${snap.enabled ? '待命' : 'zZ'}</span>
            </div>
            <div class="bubble">\${idleQuips[i % idleQuips.length]}</div>
          </div>\`;
      }
    }
    grid.innerHTML = html;

    grid.querySelectorAll('[data-stop-desk]').forEach((btn) => {
      const taskId = btn.getAttribute('data-stop-desk');
      const key = 'stop:' + taskId;
      if (busyJobOps.has(key)) {
        btn.disabled = true;
        btn.textContent = '收工中…';
      } else if (pendingConfirms.has(key)) {
        btn.classList.add('confirm');
        btn.textContent = '确认收工?';
      }
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        if (busyJobOps.has(key)) return;
        if (!pendingConfirms.has(key)) {
          btn.classList.add('confirm');
          btn.textContent = '确认收工?';
          const tid = setTimeout(() => {
            pendingConfirms.delete(key);
            btn.classList.remove('confirm');
            btn.textContent = '🛑 收工';
          }, 3200);
          pendingConfirms.set(key, tid);
          return;
        }
        clearTimeout(pendingConfirms.get(key));
        pendingConfirms.delete(key);
        busyJobOps.add(key);
        btn.disabled = true;
        btn.textContent = '收工中…';
        vscode.postMessage({ type: 'stopJobDirect', taskId });
      });
    });

    grid.querySelectorAll('[data-watch-desk]').forEach((el) => {
      el.addEventListener('click', (e) => {
        if (e.target.closest('[data-stop-desk]')) return;
        const tid = el.getAttribute('data-watch-desk');
        if (streamOpen && selectedStreamTaskId === tid && !e.target.closest('[data-stream]')) {
          streamOpen = false;
          document.getElementById('liveDrawer').classList.add('hidden');
          renderHeaderAndDesks(snap);
        } else {
          openStreamFor(tid);
        }
      });
    });
  }

  function renderLiveStream(snap) {
    if (!streamOpen) return;
    const allJobs = [...(snap.activeJobs || []), ...(snap.recentJobs || [])];
    if (allJobs.length === 0) {
      document.getElementById('streamFeed').innerHTML =
        '<div style="color:var(--muted);font-size:11px;padding:6px 2px">暂无任务流数据</div>';
      return;
    }

    if (!selectedStreamTaskId || !allJobs.some((j) => j.taskId === selectedStreamTaskId)) {
      selectedStreamTaskId = (snap.liveStream && snap.liveStream.taskId) || allJobs[0].taskId;
      vscode.postMessage({ type: 'selectStreamTask', taskId: selectedStreamTaskId });
    }

    const taskSelect = document.getElementById('streamTaskSelect');
    const selSig = allJobs.map((j) => j.taskId + ':' + j.status).join('|');
    if (selSig !== lastStreamSelectSig) {
      lastStreamSelectSig = selSig;
      taskSelect.innerHTML = allJobs.map((j) => {
        const prefix = j.status === 'running' ? '🔥 ' : (j.status === 'completed' ? '✅ ' : '⏱️ ');
        return \`<option value="\${esc(j.taskId)}">\${esc(prefix + j.label + ' (' + j.model + ')')}</option>\`;
      }).join('');
    }
    if (document.activeElement !== taskSelect) {
      taskSelect.value = selectedStreamTaskId;
    }

    const isStreamRunning = (snap.activeJobs || []).some((j) => j.taskId === selectedStreamTaskId);
    stopStreamBtn.classList.toggle('hidden', !isStreamRunning);
    if (isStreamRunning && !busyJobOps.has('stop:' + selectedStreamTaskId) && !pendingConfirms.has('stop:' + selectedStreamTaskId)) {
      stopStreamBtn.disabled = false;
      stopStreamBtn.classList.remove('confirm');
      stopStreamBtn.textContent = '🛑 收工';
    }

    const stream = snap.liveStream && snap.liveStream.taskId === selectedStreamTaskId
      ? snap.liveStream
      : null;
    const evs = (stream && stream.events) || [];
    const filtered = evs.filter((ev) => {
      if (streamFilter === 'thought') return Boolean(ev.thinking);
      if (streamFilter === 'tool') return ev.tools && ev.tools.length > 0;
      return true;
    });

    const renderSig = selectedStreamTaskId + '|' + streamFilter + '|' + evs.length + '|'
      + (evs.length ? (evs[evs.length - 1].turn + ':' + evs[evs.length - 1].time + ':' + evs[evs.length - 1].kind) : '');
    if (renderSig === lastStreamRenderSig) return;
    lastStreamRenderSig = renderSig;

    const feed = document.getElementById('streamFeed');
    const wasAtBottom = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 36;

    if (filtered.length === 0) {
      feed.innerHTML = '<div style="color:var(--muted);font-size:11px;padding:8px 4px">⏳ 等待事件写入中（无需打开终端，流式思考与工具调用将在此自动滚动）…</div>';
      return;
    }

    feed.innerHTML = filtered.map((ev) => {
      if (ev.kind === 'start') {
        return \`
          <div class="ev-item">
            <div class="ev-head"><span>🚀 启动任务</span><span>\${esc(ev.time)}</span></div>
            <div class="ev-thought">模型 <b>\${esc(ev.model || 'default')}</b> (\${esc(ev.effort || 'default')})</div>
          </div>\`;
      }
      if (ev.kind === 'done') {
        const badge = ev.status === 'completed' ? '✅ 已完成' : ('⚠️ ' + esc(ev.status));
        return \`
          <div class="ev-item done">
            <div class="ev-head"><span>\${badge}</span><span>\${esc(ev.time)}\${ev.elapsedSeconds != null ? ' · ' + fmtDur(ev.elapsedSeconds) : ''}</span></div>
          </div>\`;
      }
      const hasThought = Boolean(ev.thinking);
      const hasTools = ev.tools && ev.tools.length > 0;
      const cls = hasThought ? 'thought' : (hasTools ? 'tool' : '');
      const turnLabel = ev.turn != null ? ('Turn #' + ev.turn) : esc(ev.kind);
      const thoughtHtml = hasThought
        ? \`<div class="ev-thought">💭 \${esc(ev.thinking.length > 180 ? ev.thinking.slice(0, 179) + '…' : ev.thinking)}</div>\`
        : (ev.text ? \`<div class="ev-thought">💬 \${esc(ev.text.length > 160 ? ev.text.slice(0, 159) + '…' : ev.text)}</div>\` : '');
      const toolsHtml = hasTools
        ? \`<div class="ev-tools">\${ev.tools.slice(0, 4).map((t) => \`<span class="tool-chip">🔧 \${esc(t)}</span>\`).join('')}</div>\`
        : '';
      const fallbackHtml = (!thoughtHtml && !toolsHtml && ev.activity)
        ? \`<div class="ev-thought">\${esc(ev.activity)}</div>\`
        : '';
      return \`
        <div class="ev-item \${cls}">
          <div class="ev-head"><span>\${turnLabel}</span><span>\${esc(ev.time)}</span></div>
          \${thoughtHtml}\${toolsHtml}\${fallbackHtml}
        </div>\`;
    }).join('');

    if (wasAtBottom) {
      feed.scrollTop = feed.scrollHeight;
    }
  }

  function renderStatsBreakdown(snap) {
    if (!statsExpanded) return;
    const bucket = (statsRange === 'days30' ? snap.days30Stats : (statsRange === 'allTime' ? snap.allTimeStats : snap.days7Stats))
      || { tasks: 0, completed: 0, timeouts: 0, turns: 0, toolCalls: 0, durationSeconds: 0, contextTokens: 0, byModel: [] };
    const okPct = bucket.tasks > 0 ? Math.round((bucket.completed / bucket.tasks) * 100) : 100;
    document.getElementById('statsSummaryLine').innerHTML = \`
      <span>成功率 <b>\${okPct}%</b> (\${bucket.completed}/\${bucket.tasks} 单\${bucket.timeouts ? ' · 超时 ' + bucket.timeouts : ''})</span>
      <span>工具调用 <b>\${bucket.toolCalls || 0}</b> 次 · 累计耗时 <b>\${fmtDur(bucket.durationSeconds)}</b></span>
    \`;

    const listEl = document.getElementById('modelBreakdownList');
    if (!bucket.byModel || bucket.byModel.length === 0) {
      listEl.innerHTML = '<div style="color:var(--muted);font-size:11px">该时间段暂无记录</div>';
      return;
    }
    listEl.innerHTML = bucket.byModel.map((m) => \`
      <div class="model-stat-row">
        <div class="model-stat-top">
          <span class="model-stat-name">🤖 \${esc(m.model)}</span>
          <span class="model-stat-nums">\${m.tasks} 单 / \${m.turns} 轮 · <b>~\${fmtTok(m.contextTokens)}</b> (\${m.sharePct}%)</span>
        </div>
        <div class="model-bar-track">
          <div class="model-bar-fill" style="width:\${Math.max(3, m.sharePct)}%"></div>
        </div>
      </div>
    \`).join('');
  }

  function bindTwoClickOp(btn, key, confirmText, runFn) {
    btn.addEventListener('click', () => {
      if (busyJobOps.has(key)) return;
      if (!pendingConfirms.has(key)) {
        btn.classList.add('confirm');
        const orig = btn.textContent;
        btn.textContent = confirmText;
        const tid = setTimeout(() => {
          pendingConfirms.delete(key);
          btn.classList.remove('confirm');
          btn.textContent = orig;
        }, 3200);
        pendingConfirms.set(key, tid);
        return;
      }
      clearTimeout(pendingConfirms.get(key));
      pendingConfirms.delete(key);
      busyJobOps.add(key);
      btn.disabled = true;
      btn.textContent = '处理中…';
      runFn();
    });
  }

  function render(snap) {
    currentSnap = snap;
    renderEngineDeck(snap);
    renderHeaderAndDesks(snap);

    // Auto-open live stream when an active worker starts running (if not manually closed)
    renderLiveStream(snap);

    // Pending Worktrees (inline 2-click confirm, zero OS popups!)
    const pending = (snap.recentJobs || []).filter((j) => j.hasPendingWorktree);
    const wtCard = document.getElementById('wtCard');
    if (pending.length > 0) {
      wtCard.classList.remove('hidden');
      document.getElementById('wtCount').textContent = pending.length + ' 个分支';
      const wtList = document.getElementById('wtList');
      wtList.innerHTML = pending.slice(0, 4).map((j) => \`
        <div class="job-row">
          <div class="job-main" data-progress="\${esc(j.progressFile)}">
            <div class="job-title">🌿 \${esc(j.branch)}</div>
            <div class="job-sub">\${esc(j.taskId)} · \${esc(j.model)} · \${j.turns}轮</div>
          </div>
          <div class="btn-group">
            <button class="mini-btn primary" data-merge="\${esc(j.taskId)}">🔀 合并</button>
            <button class="mini-btn danger" data-clean="\${esc(j.taskId)}">🧹 清理</button>
          </div>
        </div>\`).join('');
      wtList.querySelectorAll('[data-progress]').forEach((el) =>
        el.addEventListener('click', () => vscode.postMessage({ type: 'openProgress', filePath: el.getAttribute('data-progress') }))
      );
      wtList.querySelectorAll('[data-merge]').forEach((btn) => {
        const taskId = btn.getAttribute('data-merge');
        bindTwoClickOp(btn, 'merge:' + taskId, '确认合并?', () => {
          vscode.postMessage({ type: 'mergeJobDirect', taskId });
        });
      });
      wtList.querySelectorAll('[data-clean]').forEach((btn) => {
        const taskId = btn.getAttribute('data-clean');
        bindTwoClickOp(btn, 'clean:' + taskId, '确认清理?', () => {
          vscode.postMessage({ type: 'cleanJobDirect', taskId });
        });
      });
    } else {
      wtCard.classList.add('hidden');
    }

    // KPIs & 7-Day Chart
    document.getElementById('kpiTodayTok').textContent = '~' + fmtTok(snap.todayStats.contextTokens);
    document.getElementById('kpiTodayTasks').textContent = snap.todayStats.tasks + ' 单';
    document.getElementById('kpiTodayTurns').textContent = '今日 ' + snap.todayStats.turns + ' 轮';
    document.getElementById('kpiAllTasks').textContent = snap.allTimeStats.tasks + ' 单';
    document.getElementById('kpiAllTurns').textContent = '累计 ' + snap.allTimeStats.turns + ' 轮';

    const maxDay = Math.max(1000, ...(snap.daily7 || []).map((d) => d.contextTokens || 0));
    document.getElementById('barsChart').innerHTML = (snap.daily7 || []).map((d) => {
      const h = d.contextTokens > 0 ? Math.max(14, Math.round((d.contextTokens / maxDay) * 100)) : 6;
      const tip = d.key + ': ' + d.tasks + '单 / ' + d.turns + '轮 (~' + fmtTok(d.contextTokens) + ' tok)';
      return \`
        <div class="bar-col \${d.contextTokens === 0 ? 'zero' : ''}" title="\${esc(tip)}">
          <div class="bar-fill" style="height:\${h}%"></div>
          <div class="bar-lbl">\${esc(d.label)}</div>
        </div>\`;
    }).join('');
    renderStatsBreakdown(snap);

    // Recent Jobs
    const recList = document.getElementById('recentList');
    if (!snap.recentJobs || snap.recentJobs.length === 0) {
      recList.innerHTML = '<div style="color:var(--muted);font-size:11px;padding:4px 2px">暂无历史交工记录</div>';
    } else {
      recList.innerHTML = snap.recentJobs.slice(0, 6).map((j) => {
        const icon = j.status === 'completed' ? '✅' : (j.status === 'timeout' ? '⏱️' : '❌');
        const hint = j.offloadHint ? (' · ' + j.offloadHint) : '';
        return \`
          <div class="job-row">
            <div class="job-main" data-stream-row="\${esc(j.taskId)}" title="点击在面板内展开该任务的思考与工具流">
              <div class="job-title">\${icon} \${esc(j.label)} <span style="font-weight:400;font-size:10px;color:var(--muted)">· \${esc(j.model)}</span></div>
              <div class="job-sub">\${j.turns}轮 / \${fmtDur(j.durationSeconds)}\${esc(hint)}</div>
            </div>
            <div class="btn-group">
              <button class="mini-btn" data-stream-btn="\${esc(j.taskId)}" title="内嵌事件流">📡 流</button>
              <button class="mini-btn" data-progress-btn="\${esc(j.progressFile)}" title="打开完整 Markdown Trace">Trace</button>
            </div>
          </div>\`;
      }).join('');
      recList.querySelectorAll('[data-stream-row],[data-stream-btn]').forEach((el) => {
        el.addEventListener('click', () => {
          const tid = el.getAttribute('data-stream-row') || el.getAttribute('data-stream-btn');
          openStreamFor(tid);
        });
      });
      recList.querySelectorAll('[data-progress-btn]').forEach((el) => {
        el.addEventListener('click', () => {
          vscode.postMessage({ type: 'openProgress', filePath: el.getAttribute('data-progress-btn') });
        });
      });
    }
  }

  window.addEventListener('message', (event) => {
    const msg = event.data;
    if (!msg) return;
    if (msg.type === 'snapshot') {
      render(msg.snapshot);
    } else if (msg.type === 'focusTask' && msg.taskId) {
      openStreamFor(msg.taskId);
    } else if (msg.type === 'expandStats') {
      statsExpanded = true;
      document.getElementById('statsDrawer').classList.remove('hidden');
      document.getElementById('toggleStatsBtn').textContent = '📊 收起详单 ▴';
      if (currentSnap) renderStatsBreakdown(currentSnap);
    } else if (msg.type === 'modelsRefreshed') {
      refreshBtn.classList.remove('spinning');
      showToast(msg.ok ? ('✅ 已同步 ' + msg.count + ' 个可用模型') : ('模型同步提示: ' + msg.error), !msg.ok);
    } else if (msg.type === 'opDone') {
      if (msg.opKey) busyJobOps.delete(msg.opKey);
      showToast(msg.message, !msg.ok);
    }
  });

  // Smooth local elapsed-time counter inside Webview (zero VS Code host re-render / zero hover flicker!)
  setInterval(() => {
    if (!currentSnap || !currentSnap.activeJobs || currentSnap.activeJobs.length === 0) return;
    const nowSec = Date.now() / 1000;
    document.querySelectorAll('[data-started]').forEach((el, idx) => {
      const job = currentSnap.activeJobs[idx];
      if (!job) return;
      const liveSec = Math.max(0, nowSec - Number(el.getAttribute('data-started') || nowSec));
      el.textContent = job.turns + ' 轮 · ' + fmtDur(liveSec);
    });
  }, 1000);

  vscode.postMessage({ type: 'ready' });
</script>
</body>
</html>`;
}

module.exports = { buildStudioHtml };
