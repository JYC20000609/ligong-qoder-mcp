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
    --emerald: #10b981;
    --emerald-soft: rgba(16, 185, 129, 0.14);
    --amber: #f59e0b;
    --sky: #38bdf8;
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
  .stack { display: flex; flex-direction: column; gap: 11px; max-width: 540px; margin: 0 auto; }

  .card {
    background: var(--card-bg);
    border: 1px solid var(--card-border);
    border-radius: 12px;
    padding: 12px 13px;
    transition: border-color 0.2s ease;
  }

  /* 1. Electronic ID Badge + Mode Switch */
  .badge-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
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

  /* Pill Switch */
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

  /* 2. Micro-Workshop Theater */
  .section-head {
    display: flex; align-items: center; justify-content: space-between;
    margin-bottom: 9px; font-size: 11.5px; font-weight: 600; color: var(--muted);
  }
  .status-tag { font-size: 11px; font-weight: 600; color: var(--emerald); }
  .status-tag.working { color: var(--amber); }
  .status-tag.off { color: var(--muted); }

  .desks-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }
  .desk {
    position: relative;
    border-radius: 10px;
    padding: 9px 10px;
    border: 1px dashed var(--card-border);
    background: rgba(148, 163, 184, 0.04);
    min-height: 76px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    transition: all 0.22s ease;
  }
  .desk.busy {
    cursor: pointer;
    border-style: solid;
    border-color: rgba(16, 185, 129, 0.48);
    background: linear-gradient(180deg, rgba(16,185,129,0.10), rgba(14,165,233,0.05));
    box-shadow: 0 2px 10px rgba(16, 185, 129, 0.08);
  }
  .desk.busy:hover { border-color: #34d399; transform: translateY(-1px); }

  .desk-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
  .bot-face {
    width: 28px; height: 24px; border-radius: 6px;
    background: rgba(148,163,184,0.16); border: 1px solid var(--card-border);
    display: flex; align-items: center; justify-content: center; gap: 4px;
    position: relative; flex-shrink: 0;
  }
  .eye { width: 4px; height: 4px; border-radius: 50%; background: var(--muted); transition: all 0.2s; }
  .desk.busy .bot-face {
    background: rgba(16,185,129,0.2); border-color: #10b981;
    animation: bob 0.9s ease-in-out infinite alternate;
  }
  .desk.busy .eye { background: #34d399; box-shadow: 0 0 5px #34d399; animation: blink 3.2s infinite; }

  .sleep-z {
    font-size: 10px; color: var(--muted); opacity: 0.75;
    animation: floatZ 2.4s ease-in-out infinite;
  }
  .spark {
    font-size: 11px;
    animation: pulseSpark 0.8s ease-in-out infinite alternate;
  }

  .desk-name {
    font-size: 11.5px; font-weight: 600;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis; flex: 1;
  }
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

  /* 3. KPI Metrics + 7-Day Mini Bar Chart */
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
    align-items: end; height: 52px; padding-top: 6px;
  }
  .bar-col { display: flex; flex-direction: column; align-items: center; gap: 4px; height: 100%; justify-content: flex-end; }
  .bar-fill {
    width: 100%; max-width: 22px; min-height: 3px; border-radius: 4px 4px 2px 2px;
    background: linear-gradient(180deg, #34d399, rgba(14,165,233,0.55));
    transition: height 0.35s ease;
  }
  .bar-col.zero .bar-fill { background: rgba(148,163,184,0.18); }
  .bar-lbl { font-size: 9.5px; color: var(--muted); font-variant-numeric: tabular-nums; }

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
  }
  .mini-btn:hover { border-color: #38bdf8; color: #38bdf8; }
  .mini-btn.primary { border-color: rgba(16,185,129,0.45); background: rgba(16,185,129,0.14); color: #34d399; }
  .mini-btn.danger:hover { border-color: #f87171; color: #f87171; }

  .footer-actions { display: flex; gap: 6px; }
  .footer-actions .mini-btn { flex: 1; padding: 6px 8px; text-align: center; }
  .hidden { display: none !important; }
</style>
</head>
<body>
  <div class="stack">
    <!-- 1. Electronic Worker Badge -->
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
    </div>

    <!-- 2. Micro-Workshop 4 Desks Theater -->
    <div class="card">
      <div class="section-head">
        <span>🏗️ 微缩力工工坊 (4 工位)</span>
        <span class="status-tag" id="workshopStatus">⚡ 待命喝茶中</span>
      </div>
      <div class="desks-grid" id="desksGrid"></div>
    </div>

    <!-- 3. Pending Worktrees (shown only when present) -->
    <div class="card hidden" id="wtCard">
      <div class="section-head">
        <span>🌿 待收口隔离分支</span>
        <span id="wtCount">0</span>
      </div>
      <div class="job-list" id="wtList"></div>
    </div>

    <!-- 4. Stats & 7-Day Chart -->
    <div class="card">
      <div class="section-head">
        <span>📊 搬砖账本 (近 7 日活跃度)</span>
        <span style="cursor:pointer;color:#38bdf8" id="openStatsLink">终端详单 ↗</span>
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
    </div>

    <!-- 5. Recent Completed Tasks -->
    <div class="card">
      <div class="section-head">
        <span>🕒 最近交工记录</span>
        <span style="cursor:pointer;color:#38bdf8" id="watchAllLink">实时流 ↗</span>
      </div>
      <div class="job-list" id="recentList"></div>
    </div>
  </div>

<script nonce="${nonce}">
  const vscode = acquireVsCodeApi();
  let currentSnap = null;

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

  document.getElementById('toggleBtn').addEventListener('click', () => {
    vscode.postMessage({ type: 'toggleMode' });
  });
  document.getElementById('openStatsLink').addEventListener('click', () => {
    vscode.postMessage({ type: 'showStats' });
  });
  document.getElementById('watchAllLink').addEventListener('click', () => {
    vscode.postMessage({ type: 'watchTerminal' });
  });

  function renderDesks(snap) {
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
        html += \`
          <div class="desk busy" data-progress="\${esc(job.progressFile)}" title="点击查看 \${esc(job.taskId)} 实时思考链 Trace">
            <div class="desk-top">
              <div class="bot-face"><span class="eye"></span><span class="eye"></span></div>
              <div class="desk-name">\${modeIcon} \${esc(job.label)}</div>
              <span class="spark">⚡</span>
            </div>
            <div class="bubble">\${esc(job.lastActivity)}</div>
            <div style="display:flex;justify-content:space-between;align-items:center;margin-top:5px">
              <span class="desk-meta" data-started="\${job.startedAt}">\${job.turns} 轮 · \${fmtDur(liveSec)}</span>
              <span class="mini-btn" data-watch="\${esc(job.taskId)}" style="padding:1px 5px;font-size:9.5px">📺 盯盘</span>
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

    grid.querySelectorAll('[data-progress]').forEach((el) => {
      el.addEventListener('click', (e) => {
        const watchBtn = e.target.closest('[data-watch]');
        if (watchBtn) {
          e.stopPropagation();
          vscode.postMessage({ type: 'watchTerminal', taskId: watchBtn.getAttribute('data-watch') });
          return;
        }
        vscode.postMessage({ type: 'openProgress', filePath: el.getAttribute('data-progress') });
      });
    });
  }

  function render(snap) {
    currentSnap = snap;
    // 1. Rank & Switch
    document.getElementById('rankBadge').textContent = snap.rank.badge;
    document.getElementById('rankTitle').textContent = snap.rank.title;
    document.getElementById('rankLvl').textContent = 'Lv.' + snap.rank.level;
    document.getElementById('rankMotto').textContent = snap.rank.motto;

    const btn = document.getElementById('toggleBtn');
    const txt = document.getElementById('toggleText');
    if (snap.enabled) {
      btn.classList.remove('off');
      txt.textContent = '上工 ON';
    } else {
      btn.classList.add('off');
      txt.textContent = '摸鱼 OFF';
    }

    document.getElementById('xpLeft').textContent = '累计分担 ~' + fmtTok(snap.allTimeStats.contextTokens) + ' tok';
    document.getElementById('xpRight').textContent = snap.rank.nextTitle
      ? ('距「' + snap.rank.nextTitle + '」' + snap.rank.progressPct + '%')
      : '已满级传说称号 🏆';
    document.getElementById('xpFill').style.width = snap.rank.progressPct + '%';

    // 2. Workshop status & desks
    const st = document.getElementById('workshopStatus');
    if (snap.activeJobs.length > 0) {
      st.className = 'status-tag working';
      st.textContent = '🔥 ' + snap.activeJobs.length + ' 路热火朝天搬砖中';
    } else if (!snap.enabled) {
      st.className = 'status-tag off';
      st.textContent = '☕ 全员休假 · 大脑直做';
    } else {
      st.className = 'status-tag';
      st.textContent = '⚡ 全员待命 · 零轮询静默';
    }
    renderDesks(snap);

    // 3. Pending Worktrees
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
            <div class="job-sub">\${esc(j.taskId)} · \${j.turns}轮</div>
          </div>
          <div class="btn-group">
            <button class="mini-btn primary" data-merge="\${esc(j.taskId)}">🔀 合并</button>
            <button class="mini-btn danger" data-clean="\${esc(j.taskId)}">🧹 清理</button>
          </div>
        </div>\`).join('');
      wtList.querySelectorAll('[data-progress]').forEach((el) =>
        el.addEventListener('click', () => vscode.postMessage({ type: 'openProgress', filePath: el.getAttribute('data-progress') }))
      );
      wtList.querySelectorAll('[data-merge]').forEach((el) =>
        el.addEventListener('click', () => vscode.postMessage({ type: 'mergeJob', taskId: el.getAttribute('data-merge') }))
      );
      wtList.querySelectorAll('[data-clean]').forEach((el) =>
        el.addEventListener('click', () => vscode.postMessage({ type: 'cleanJob', taskId: el.getAttribute('data-clean') }))
      );
    } else {
      wtCard.classList.add('hidden');
    }

    // 4. KPIs & 7-Day Chart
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

    // 5. Recent Jobs
    const recList = document.getElementById('recentList');
    if (!snap.recentJobs || snap.recentJobs.length === 0) {
      recList.innerHTML = '<div style="color:var(--muted);font-size:11px;padding:4px 2px">暂无历史交工记录</div>';
    } else {
      recList.innerHTML = snap.recentJobs.slice(0, 6).map((j) => {
        const icon = j.status === 'completed' ? '✅' : (j.status === 'timeout' ? '⏱️' : '❌');
        const hint = j.offloadHint ? (' · ' + j.offloadHint) : '';
        return \`
          <div class="job-row">
            <div class="job-main" data-progress="\${esc(j.progressFile)}" title="点击打开完整思考链 progress.md">
              <div class="job-title">\${icon} \${esc(j.label)}</div>
              <div class="job-sub">\${j.turns}轮 / \${fmtDur(j.durationSeconds)}\${esc(hint)}</div>
            </div>
            <button class="mini-btn" data-progress-btn="\${esc(j.progressFile)}">Trace</button>
          </div>\`;
      }).join('');
      recList.querySelectorAll('[data-progress],[data-progress-btn]').forEach((el) => {
        el.addEventListener('click', () => {
          const fp = el.getAttribute('data-progress') || el.getAttribute('data-progress-btn');
          vscode.postMessage({ type: 'openProgress', filePath: fp });
        });
      });
    }
  }

  window.addEventListener('message', (event) => {
    const msg = event.data;
    if (msg && msg.type === 'snapshot') {
      render(msg.snapshot);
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
