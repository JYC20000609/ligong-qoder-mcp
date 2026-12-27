<div align="center">

<img src="assets/logo.svg" alt="Ligong Logo" width="84" height="84" />

# ligong-qoder-mcp

[简体中文](README.md) | [English](README.en.md)

**主脑负责想清楚与验收，力工负责干明白与跑通。**

把昂贵但聪明的主力模型（Architect）与免费/高配额的本地 Worker（Ligong）接成一条流水线的 CLI + MCP Server：默认调度 `qodercli`，支持可插拔 `codex` 后端；写活进隔离 worktree，重审查进只读 `bwrap` 沙箱，进度实时可见，分档策略一键切换。

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-2.x-6B4FBB?logo=anthropic&logoColor=white)](https://modelcontextprotocol.io/)
[![uv](https://img.shields.io/badge/Package_Manager-uv-DE5FE9?logo=astral&logoColor=white)](https://docs.astral.sh/uv/)
[![CI](https://github.com/qianxunslimg/ligong-qoder-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/qianxunslimg/ligong-qoder-mcp/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/qianxunslimg/ligong-qoder-mcp?color=10B981)](https://github.com/qianxunslimg/ligong-qoder-mcp/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-10B981)](LICENSE)
[![Default Model](https://img.shields.io/badge/Default-Auto_(auto)-2563EB)](#env)

[三步上手](#quickstart) •
[控制台](#console) •
[分工策略](#profiles) •
[架构流程](#architecture) •
[CLI 命令](#cli) •
[MCP 模式](#mcp) •
[多大脑接入](#multi-brain) •
[环境变量](#env)

</div>

---

**Ligong（力工）不做“全能 AI”的梦，它只干一件事：替主脑跑腿。**

- 🧠 **Architect（主脑）**：想清楚、拆方案、写 Spec、看 `git diff` 做验收。
- 🛠️ **Ligong（力工）**：进隔离 worktree 写代码、跑测试、翻大日志，带着结构化结果与差异回来。
- 🎚️ **三档分工**：`主模型优先` / `均衡协作`（默认）/ `力工优先`，一条命令同步全部大脑规则、Skill 与运行时 Hook。

---

<a id="quickstart"></a>
## 🚀 三步上手

**前置**：Python `>= 3.10`、[`uv`](https://docs.astral.sh/uv/)、已安装并登录 `qodercli`（或 `codex` CLI）；`--read-only` 额外需要 Linux、Bubblewrap（`bwrap`）与可用用户命名空间。

```bash
# 1) 安装并把 CLI 链到 PATH
git clone git@github.com:qianxunslimg/ligong-qoder-mcp.git
cd ligong-qoder-mcp && uv sync
ln -sf "$PWD/.venv/bin/ligong" ~/.local/bin/ligong

# 2) 接入主脑（antigravity / codex / claude / vscode 任选，可全装）
ligong setup antigravity      # 或：ligong setup codex / claude / vscode
ligong doctor                 # 检查 qodercli、codex、git 与 bwrap 只读沙箱
ligong models                 # 查看当前账号可用模型

# 3) 派一个活；主脑看 diff 验收后合并或清理
ligong run --cwd /path/to/repo --worktree-name feat-auth \
  "在 src/auth.py 实现 JWT 校验并补全单测，最后运行 pytest -q"
ligong merge <task_id>        # 满意：提交 worktree、合并回主分支并清理
ligong clean <task_id> --force  # 放弃：强制移除 worktree 与临时分支
```

> 不想敲命令？`ligong setup vscode` 会打包并安装状态栏胶囊与侧边栏控制台到本机的 `code` / `cursor` / `windsurf` / `codium`，切档、派活、看实时流、合并、清理都能点出来。

---

<a id="console"></a>
## 🖥️ VS Code 控制台

零终端依赖的侧边栏工坊：实时读取本地状态与 `events.jsonl`，把“现在谁在干活、省了多少、哪单挂了”摊开给你看。

<table>
  <tr>
    <td align="center" width="50%">
      <img src="assets/console-overview.png" width="340" alt="Ligong Console — 总览" />
      <br/><sub><b>总览</b>：3 档分工滑块、运行队列、待处理分支、7 日用量与最近记录</sub>
    </td>
    <td align="center" width="50%">
      <img src="assets/console-stream.png" width="340" alt="Ligong Console — 实时事件流与模型分布" />
      <br/><sub><b>实时事件流</b>：逐轮思考、工具调用链、最终状态与按模型用量明细</sub>
    </td>
  </tr>
</table>

- **三档分工滑块**：`主模型优先 | 均衡协作 | 力工优先` 一点即切，同步更新所有已接入主脑的规则、Skill 与 Hook，无需逐个改文件；顶部同步显示当前模型、推理强度与开关状态。
- **实时事件流**：从 `events.jsonl` 读取每轮思考与工具调用（如 `Read(...)` / `Edit(...)` / `Bash(...)`），支持按任务切换、筛选与优雅停止，已写好的 diff 不会丢。
- **内联失败诊断**：失败/超时任务直接在列表里展示错误摘要，点开完整输出可看 `errors[]`、`raw_stdout_tail`、`stderr` 与续修建议，不用猜 Worker 卡在哪。
- **去重待处理分支**：多个任务共用同一个 worktree 时合并成一张卡片并标注 `· N 单共用`；该 worktree 仍有活跃任务时自动隐藏，避免重复操作。
- **零终端直连操作**：合并、清理、停止、切模型与查看 Trace 都在悬停卡片或控制台内完成。

---

<a id="profiles"></a>
## 🎚️ 分工策略与省额参考（Delegation Profiles & Expected Savings）

| 档位 | 开关 / 命令 | 主模型（Brain）负责 | Ligong（Worker）负责 | 编码任务参考省额 |
| :--- | :--- | :--- | :--- | :---: |
| **已暂停** | `ligong off` | 100% 主模型直连；停用自动委派与运行时 Hook | 不自动委派（显式 `ligong` 命令仍可手动使用） | — |
| **主模型优先 (`heavy`)** | `ligong mode heavy` | 日常编码、重构、文档、方案权衡、diff 验收、交互与宿主操作 | 高噪音隔离（大日志/数据集、跨仓审计，`--read-only`）与独立并行任务（`batch`） | **~30–45%** |
| **均衡协作 (`balanced` · 默认)** | `ligong mode balanced` | 需求澄清、架构/方案决策、设计文档/RFC、局部小修+快测、`git diff` 验收、交互与宿主操作 | 宽范围代码/PR 审计、深度 Review、大日志/数据分析（`--read-only`）；方案明确后的多组件实现、大重构、重测试/CI 循环（`run` / `batch`） | **~50–65%** |
| **力工优先 (`eco`)** | `ligong mode eco` | 仅需求澄清、方案决策、精简 Spec、基于已有结果的综合与最终输出、diff/摘要验收、极小内联修改、交互与宿主操作 | 探索/审查/重本地日志与数据处理、编码、测试/CI 循环、从原始资料撰写长文档/报告（`run` / `batch`，非 Git 目录用 `--no-worktree`），只回传精简结构化摘要 | **~65–80%** |

> [!NOTE]
> **参考省额怎么读**：区间针对典型编码任务（多文件修改、审计、日志/数据分析、重测试循环），不是账单承诺。实际省额随任务体量与主脑上下文管理浮动：任务越重、中间读写与反复跑测越多，分担越明显；如果主脑先把大段原始材料读进上下文再派活，或者上下文无限膨胀，收益会被吃掉。建议给 Worker 精简 Spec 与精确坐标，只验收结构化摘要与 `git_diff`，并在里程碑处 `/compact`。几百行内的小改动、问答和架构权衡，主脑直接做通常更快。

---

## 💡 为什么需要 Ligong？

主脑很贵，力工很耐用，但“让聪明模型顺手把脏活也干了”通常既不省钱也不省心：

| 痛点 | 传统做法 / 裸调 MCP | ⚡ Ligong 方案 |
| :--- | :--- | :--- |
| **烧主脑额度** | 定时器反复查岗，每 1~2 分钟重传全上下文空转 | **零轮询**：CLI 本地执行；宿主支持后台完成通知时，主脑等结束再验收 |
| **MCP 3 分钟超时** | 同步调用超过 180s 直接 `context deadline exceeded` | CLI 无 180s 限制；MCP 用 `asyncio.shield` 防取消，`wait_seconds` 上限 150s，未完成干净返回 `status='running'` + `next_action` |
| **大任务串行慢** | 20+ 文件单路啃到超时，还吐空白错误 | **`ligong batch` 单命令并行**：默认不限并发（`--concurrency N` 可选限流），全部结束只唤醒主脑 1 次 |
| **Worker 空转跑飞** | 一直改不动文件或无限兜圈，最后只给一句超时 | **活性看门狗 + 防空转 + 轮次上限**：`--idle-timeout 300` / `--max-runtime 3600` / `--no-edit-turns 160` / `--max-turns 240`，停机时给出 `resume_hint` |
| **黑盒排错** | `-o json` 结束才吐 stdout；错误只看到 `exit 1` | **实时 `stream-json` + 全量诊断**：`progress.md` / `events.jsonl` 实时落盘，解析 qodercli JSON `errors[]`，并保留 `raw_stdout_tail`、`stderr`、`partial_text` |
| **污染主工作区** | 力工直接在当前分支乱改，回滚困难 | **独立 Git Worktree** + `review` / `merge` / `clean`；合并遇冲突自动 `git merge --abort` |
| **启动卡顿** | `qodercli` 自动加载外部 Office/Context MCP 插件 | 默认 **`--strict-mcp-config`** 秒级冷启动；确需外部 MCP 时显式 `--allow-external-mcp` |

---

<a id="architecture"></a>
## 🧭 架构与工作流

```mermaid
flowchart LR
    U["👤 开发者提出需求"] --> B["🧠 主力大脑<br/>Architect · 规划与验收"]
    B -->|"需求澄清 / 小改动 / diff 验收"| B
    B -->|"写清 Spec、精确坐标与验收命令"| C{"⚡ ligong CLI"}

    C -->|"单个边界清晰的任务"| R["ligong run<br/>隔离 worktree / --read-only"]
    C -->|"可自然拆分的独立工作"| BA["ligong batch<br/>默认不限并发 · --concurrency N 可选"]

    R --> W1["⚙️ Worker 后端<br/>qodercli / codex · stream-json"]
    BA --> W2["⚙️ Worker A<br/>worktree / 只读沙箱"]
    BA --> W3["⚙️ Worker B<br/>worktree / 只读沙箱"]
    BA --> W4["⚙️ Worker N ..."]

    W1 --> AGG["📦 结构化 JSON + git_diff<br/>progress.md · events.jsonl · 诊断"]
    W2 --> AGG
    W3 --> AGG
    W4 --> AGG

    AGG -->|"全部结束 · 仅唤醒 1 次"| REV["🔍 主脑验收 Diff 与测试"]
    REV -->|"通过"| M["🔀 ligong merge"]
    REV -->|"局部返工"| RES["🔄 ligong run -r session_id"]
    REV -->|"放弃改动"| CL["🧹 ligong clean --force"]
```

> 超长任务可用 `ligong start` 脱离 Shell 在后台起跑，再用 `ligong wait <task_id>` 或 `ligong status <task_id>` 接回来；`ligong watch` 可在终端实时围观思考与工具调用流。

---

<a id="guardrails"></a>
## 🛡️ 关键护栏（v0.2.0+）

- **活性看门狗**：默认 `--idle-timeout 300`（连续 5 分钟没有可识别的进度事件才判卡死，`0` 关闭）与 `--max-runtime 3600`（单任务总时长安全上限，`0` 不限）。正常持续产出事件的长任务不会被短墙钟误杀；中断按 `SIGINT → SIGTERM → SIGKILL` 优雅退出。
- **防空转与轮次上限**：`--no-edit-turns 160` 用于写任务——连续多轮 `write_tool_calls == 0` 达到阈值时执行一次 git 脏检查；若工作区确有改动则视为已验证并继续，否则以 `timeout_reason=no_edit_spin` 止损并给出 `resume_hint`。`--read-only` 自动跳过该检查，`0` 可关闭。`--max-turns 240` 是单任务轮次硬上限（`0` 可关闭）。
- **Avoid Serial Chaining（避免串行冷启动）**：把“调查事实”和“产出交付物”合并进同一轮 Worker（或拆成并行 `ligong batch` 分片）；当所需事实/指标已经在主脑里时，直接写最终综合，不再为了同一份工作反复冷启动第二个 Worker。
- **完整错误诊断**：解析 qodercli JSON 中的 `errors[]`（数组或字符串）、`error`、`message`、`error_code`，并保留 `raw_stdout_tail` 与 `stderr`；失败/超时/取消结果附带 `partial_text`、`tool_trace_tail`、`timeout_reason`、`termination_method`、`session_resumable` 与可直接复用的 `resume_hint`。终端默认输出精简 JSON（省略 `null`/空字段），落盘 `result.json` 始终全量，`--full-json` 可让终端也输出全量。
- **只读 `bwrap` 沙箱**：`--read-only` 使用 Bubblewrap 将宿主文件系统只读挂载给 Worker（`--ro-bind / /`），配私有 `HOME`（`/dev/shm/ligong-home`）与私有 `/tmp`，按需只读挂载 Worker 登录配置，宿主项目保持零改动。需要落盘报告时，用 `--output-dir` 传一个项目外的专用空目录，Ligong 会把它挂载为可写并通过 `LIGONG_OUTPUT_DIR` 暴露给 Worker。注意：该模式不限制网络访问，也不隐藏宿主机其他可读文件；沙箱内的临时会话随退出消失，不支持 `-r` 续跑。
- **Git Worktree 隔离与安全落地**：写任务默认创建分支 `qoder/<slug>` 与独立 worktree（根目录 `QODER_MCP_WORKTREE_ROOT`，默认 `~/.cache/qoder-mcp/worktrees`），同一工作树只允许一个写任务。人工修改或中断后先用 `ligong review <task_id>` 纯本地刷新 diff 与合并快照；`ligong merge <task_id>` 要求目标仓库干净且仍在原分支，自动提交并合并，冲突时自动 `git merge --abort`；放弃用 `ligong clean <task_id> --force`。非 Git 目录或续修已有工作树可用 `--no-worktree`，原目录已有改动会记入 `preexisting_files_excluded` 提醒核对。

---

<a id="cli"></a>
## 🛠️ CLI 使用指南

### 1. 单任务派发（`ligong run`）

```bash
# ✍️ 写代码：默认自动建隔离 worktree，qoder 后端（Auto · auto）
ligong run --cwd /path/to/repo --worktree-name feat-auth \
  "在 src/auth.py 实现 JWT 校验并补全单测，完成后运行 pytest -q"

# 🧠 换 Codex 当力工：复用同一套 worktree / 看门狗 / 进度流 / 只读沙箱 / merge
ligong run --backend codex --cwd /path/to/repo --read-only \
  "深度审查当前改动中的并发与边界条件问题"

# 📖 只读审查：宿主项目零写入（Linux + bwrap）
ligong run --cwd /path/to/repo --read-only \
  "基于 git diff main..HEAD 做代码审查并输出分级问题清单"

# 📄 长 Spec 文件输入
ligong run --cwd /path/to/repo --worktree-name refactor-db -f /tmp/spec.md

# 🔄 原会话续修（保留上一轮上下文）
ligong run --cwd <worktree_path> --no-worktree -r <session_id> \
  "修复 Review 中指出的边界条件并重跑单测"

# 📊 只读分析并把持久报告写到专用输出目录
report_dir="$(mktemp -d)"
ligong run --cwd /path/to/repo --read-only --output-dir "$report_dir" \
  '分析日志并在 $LIGONG_OUTPUT_DIR 下生成 report.md'
```

> [!IMPORTANT]
> 写任务默认要求 Git 仓库并创建独立 worktree；探测失败会停止。`--no-worktree` 允许直接写入原目录，适用于非 Git 输出任务或已有工作树续修。
>
> 固定默认提示词会让 Worker 优先并行读取、用单次脚本做批量检查、保持输出精简，并禁止无谓的嵌套子代理或临时跨容器构建。执行器要求进程正常退出且产出有效的 `stream-json` 最终 `result`，只打印启动信息或普通文本会被判失败。

### 2. 持久化后台任务（`ligong start` / `status` / `wait` / `watch` / `jobs` / `stop` / `prune`）

担心外层客户端 Shell 超时断连时，直接启动脱离 Shell 的持久化后台任务：

```bash
# 🚀 后台脱离启动，返回 task_id 与 progress_file
ligong start --cwd /path/to/repo --worktree-name big-refactor -f /tmp/spec.md

# 👀 查看实时轮次、idle 秒数与进展尾部（不阻塞）
ligong status <task_id>

# ⏳ 阻塞等待直到完成并输出 JSON（stderr 实时刷进度；--wait-seconds 可分段等待，不杀后台任务）
ligong wait <task_id>

# 📺 终端实时围观：默认跟踪当前运行中的全部任务（含 batch 多路）；无任务时回放最近一次
ligong watch
ligong watch <task_id>

# 📋 最近任务列表 / 🛑 优雅停止 / 🧹 清理旧记录
ligong jobs --limit 20
ligong stop <task_id>
ligong stop <task_id> --force     # 仅对 start 创建的独立后台任务，5 秒宽限后强制
ligong prune --days 30            # 默认只预览；确认后加 --apply 删除
```

> [!NOTE]
> `stop` 先写入单任务停止请求，返回 `stopping` 表示请求已提交，可用 `wait` 确认最终状态。Linux 上的 `--force` 仅适用于 `start` 创建的独立后台任务，会核对进程身份、所属用户、会话与任务目录后通过 pidfd 终止；共享进程、旧记录或身份不匹配时拒绝执行。`prune` 默认 dry-run，只清理已结束且没有现存 worktree 的已知任务文件，跳过活跃任务、未知文件、失败任务与统计账本。
>
> **告别黑盒**：`run` / `batch` / `wait` 运行期间自动把每轮的思考摘要与工具调用以极简单行刷到 `stderr`（不污染 `stdout` 的结构化 JSON，可用 `-q` 或 `LIGONG_QUIET=1` 静音），完整思考链与轨迹落盘在 `progress.md` 与 `events.jsonl`。

### 3. 多路并行批处理（`ligong batch`）

准备任务清单 `/tmp/tasks.json`：

```json
[
  {
    "name": "part-core",
    "read_only": true,
    "prompt": "审查 core 模块 5 个核心文件并给出边界分析..."
  },
  {
    "name": "part-cli",
    "read_only": true,
    "prompt": "审查 cli 与 backend 集成逻辑及文档一致性..."
  },
  {
    "name": "tests",
    "use_worktree": true,
    "prompt": "运行全量 pytest 并汇报失败用例与耗时..."
  }
]
```

一条命令并发执行：

```bash
# 默认不限并发（--concurrency 0），所有独立任务一起拉起；需要限流时传 --concurrency N
ligong batch --cwd /path/to/repo --tasks-file /tmp/tasks.json
```

批处理项可逐项覆盖 `name`、`prompt`、`cwd`、`backend`、`use_worktree`、`worktree_name`、`read_only`、`output_dir`、`model`、`reasoning_effort`、`idle_timeout`、`timeout` 等字段，因此可以在同一批里混编 `qoder` / `codex`、只读审查与写代码任务。

### 4. 重新验收、合并与清理（`ligong review` / `merge` / `clean`）

- **互斥与快照**：同一托管 worktree 同时只允许一个写任务；人工改过工作树或接管中断/超时任务前，先运行 `ligong review <task_id>`（纯本地生成最新 diff 与快照，不调用模型）。
- **合并与清理**：目标仓库须干净且仍在原分支，遇冲突自动 `git merge --abort`。

```bash
ligong review <task_id>             # 🔍 刷新 diff 与合并快照
ligong merge <task_id>              # ✅ 自动提交 → 合并回主分支 → 清理临时分支
ligong merge <task_id> --no-cleanup # 合并但保留 worktree 与分支
ligong clean <task_id> --force      # 🗑️ 放弃改动并强制清理
```

> [!TIP]
> `run` / `batch` / `wait` 的终端 `stdout` 默认输出精简 JSON；落盘 `result.json` 保留全量字段，需要完整终端输出可加 `--full-json`。任务完成后会在 `usage.offload_hint`（以及 `batch` 顶层 `offload_hint`）给出确定性节省提示：在 Antigravity 会话中读取当前 `transcript.jsonl` 的本轮大脑消耗，显示 `本轮省 ~XXk tok (~XX%)`；批量子任务显示 `子任务分担 ~XXk tok`；独立终端显示 `单任务省 ~XXk tok (~XX%)`。`ligong doctor` 会同时检查 `qodercli`、`codex`、`git` 与 `bwrap` 只读沙箱可用性。

### 5. 令牌与工作量遥测（`ligong stats`）

每次任务的令牌估算与工作量指标会追加写入本地账本 `~/.cache/ligong/stats.jsonl`（可用 `LIGONG_STATS_FILE` 覆盖），并可与 Antigravity / Codex 大脑转录对比：

```bash
ligong stats                    # 查看任务与大脑转录的令牌/工作量仪表盘
ligong stats --days 7           # 只看最近 7 天
ligong stats --json             # JSON 输出，便于脚本消费
ligong stats --brain codex      # 只看某个大脑（all / antigravity / codex）
ligong stats --no-brain         # 跳过大脑转录对比（等价 --brain none）
ligong stats --stats-file /path/to/stats.jsonl
```

> [!NOTE]
> Worker 报告值可能为零。Ligong 的字符估算、上下文占用与 Codex 会话累计计数口径不同，直接相减不能等同于真实节省；按天查询优先使用事件时间与窗口内增量，缺少时间戳的旧记录回退到文件修改时间。

---

<a id="mcp"></a>
## 🔌 MCP Server 模式

在 **Claude Desktop / Cursor / Zed** 等仅支持 MCP 的客户端里，可直接使用内置的 `ligong-mcp` 标准 stdio 服务：

```json
{
  "mcpServers": {
    "ligong": {
      "command": "/abs/path/to/ligong-qoder-mcp/.venv/bin/ligong-mcp",
      "env": {
        "QODERCLI_BIN": "/home/user/.local/bin/qodercli",
        "QODER_DEFAULT_MODEL": "Auto",
        "QODER_DEFAULT_REASONING_EFFORT": "auto"
      }
    }
  }
}
```

<details>
<summary>📋 查看 MCP 模式暴露的全部 11 个工具</summary>

| 工具名 | 用途 |
| :--- | :--- |
| `list_qoder_models` | 列出当前 `qodercli` 账号可用模型与默认配置 |
| `dispatch_to_qoder` | 派发任务；内置安全等待（默认 120s，上限 150s）防 MCP 超时，未完成自动转后台不杀进程 |
| `run_qoder_batch` | 单命令并行派发多个任务（`concurrency=0` 默认不限并发；安全等待后未完成返回 `status='running'` + `next_action`） |
| `wait_qoder_task` | 继续阻塞等待后台任务完成并返回完整结果与 `git_diff` |
| `start_qoder_task` | 立即后台起跑任务（便于并行多开） |
| `get_qoder_task` | 查询任务实时进度（`turns_completed`、`last_activity`）或最终结果 |
| `list_qoder_tasks` | 查看当前 MCP 会话内的全部任务 |
| `cancel_qoder_task` | 终止运行中的后台任务 |
| `review_qoder_worktree` | 按任务 ID 重新生成差异与合并快照，不调用模型 |
| `merge_qoder_worktree` | 自动提交、合并回主分支并清理 worktree（冲突自动回滚） |
| `cleanup_qoder_worktree` | 移除 worktree（可选删除临时分支） |

</details>

---

<a id="multi-brain"></a>
## 🧠 多大脑接入与全局命令

`ligong setup <brain>` 幂等接入不同主脑：只替换 `<!-- QODER_WORKER_START/END -->`（Codex MCP 配置为 `# LIGONG_MCP_START/END`）标记块，不碰你的其他自定义规则；支持 `--dry-run` 预览。

| 主脑 | 安装命令 | 写入内容 | 用量统计 |
| :--- | :--- | :--- | :--- |
| **Antigravity** | `ligong setup antigravity`<br/>`ligong setup antigravity --no-hooks` | `~/.gemini/GEMINI.md`（Phase 0 分工规则）+ `~/.gemini/config/skills/qoder-worker/SKILL.md` + `~/.gemini/config/plugins/ligong-orchestrator/`（`plugin.json` 与 `hooks.json` 运行时钩子） | `ligong stats --brain antigravity` |
| **Codex CLI / VS Code Codex** | `ligong setup codex`<br/>`ligong setup codex --with-mcp` | `~/.codex/AGENTS.md` + `~/.codex/skills/qoder-worker/SKILL.md`；`--with-mcp` 额外写入 `~/.codex/config.toml` 的 `[mcp_servers.ligong]` 块 | `ligong stats --brain codex` |
| **Claude Code** | `ligong setup claude` | `~/.claude/CLAUDE.md` | — |
| **VS Code / Cursor / Windsurf / VSCodium** | `ligong setup vscode` | 打包 `vscode-ligong` VSIX 并安装到已检测到的编辑器；提供状态栏胶囊与侧边栏控制台 | 控制台 / 悬停卡片直达 |

同时自动安装的 Antigravity 原生生命周期钩子（`~/.gemini/config/plugins/ligong-orchestrator/hooks.json`）：

- **`PreToolUse`（`ligong-subagent-guard`）**：拦截主脑为代码/数据工作调用的内置 `invoke_subagent`（`research` / `self`），引导改用 `ligong`；`browser` / `image-generator` 等非编码子代理继续放行；同时为以 `ligong` 开头的执行命令补齐摘要前缀，跳过远程/外部命令。支持用 GEMINI.md 中的 `<!-- LIGONG_SCOPE_START/END -->` 区块与 `LIGONG_EXCLUDE_PATHS` 排除目录。
- **`PreInvocation`（`ligong-agent-usage-reminder`）**：按当前档位自适应提醒——`heavy` 仅对长探索（≥10 步）与长会话（≥60 步）发声；`balanced` 在连续自改 ≥3 个文件或探索 ≥5 步时提醒；`eco` 更早（≥2 文件 / ≥4 步）。提醒带防抖冷却（12 步），并包含 post-Ligong 徽标漂移检查（8 步）与大上下文（≥180k tokens）`/compact` 提示。

### 全局开关、策略与常用命令

```bash
ligong mode eco          # 🔋 力工优先：主脑只留决策、Spec 与验收
ligong mode balanced     # ⚖️ 均衡协作（默认）：方案与局部小修在主脑，重活与审计交力工
ligong mode heavy        # ⚡ 主模型优先：日常开发主脑直做，只隔离高噪音与并行任务
ligong off / ligong on   # ⏸️ 暂停 / 恢复自动委派（保留已选档位）
ligong mode              # 🔍 查看当前开关、档位与默认模型状态
ligong model Auto -e auto  # ⚙️ 切换默认力工模型与推理强度（持久化到 state.json）
ligong model --reset     # 🔄 恢复内置默认（qoder · Auto · auto）
```

| 命令 | 作用 |
| :--- | :--- |
| `ligong mode [heavy\|balanced\|eco]` | 切换分工档位并同步已安装的大脑规则、Skill 与 Hook（省略参数显示 `status`） |
| `ligong on` / `ligong off` | 全局开启 / 暂停自动委派与运行时 Hook |
| `ligong model [模型] [-e 强度] [-b qoder\|codex] [--reset]` | 查看或持久化默认 Worker 后端、模型与推理强度，支持 `--dry-run` |
| `ligong watch [task_id]` | 终端跟随运行中任务（含 batch 多路）的思考与工具调用流 |
| `ligong doctor` | 一键检查 `qodercli`、`codex`、`git`、`bwrap` 与默认看门狗配置 |
| `ligong stats [--days N] [--json] [--brain ...]` | 查看任务与主脑转录的令牌/工作量遥测 |
| `ligong prune --days N [--apply]` | 默认预览、确认后清理过期的已完成本地任务记录 |

<details>
<summary>📝 查看 <code>ligong setup antigravity</code> 写入的 Phase 0 规则（当前 <code>balanced</code> / <code>eco</code> 角色边界）</summary>

`balanced`（默认，Architect/Editor Mode）核心角色边界：

```markdown
- Phase 0 Intent Gate (`balanced` — Decision, Localized Fixes & Docs on Brain; Audits & Substantial Implementation on Worker):
  1. Architect, Docs & Localized Fixes (Brain): requirement clarification, architecture/design decisions, design docs/RFCs, localized bug fixes with quick tests, `git diff` acceptance review, and interactive or host-only external operations.
  2. Exploration & Isolation (MUST delegate via `ligong run --read-only` / `ligong batch --read-only`): wide codebase/PR audits, deep reviews, and large log/data analysis (`--output-dir <empty_dir>` for persistent reports).
  3. Substantial Post-Design Execution (MUST delegate via `ligong run` / `ligong batch`): once spec & acceptance checks are clear, delegate substantial multi-component implementation, broad refactoring, and heavy test/CI fix loops (`--no-worktree` for non-git dirs) — even if Brain already inspected files while planning.
  4. No Built-in Subagents: NEVER spawn `invoke_subagent` (`research` / `self`) for code/data work — always route to `ligong` (non-coding `browser` / `image-generator` subagents stay allowed).
```

`eco`（力工优先，Minimal-Brain Orchestrator）核心角色边界：

```markdown
- Phase 0 Intent Gate (`eco` — Pure Orchestrator — Offload Heavy Read/Write Work to Preserve Brain Context):
  1. Pure Orchestrator (Brain ONLY): requirement clarification, design decisions, concise spec writing, synthesizing/writing final output from already-gathered results, `git diff` / summary acceptance review, tiny inline edits, and interactive or host-only external operations.
  2. Offload Read/Write Work (MUST delegate via `ligong run` / `ligong batch`): delegate exploration, reviews, heavy local data/log processing (`--read-only`), coding, test/CI loops, and heavy long-form document/report drafting from raw sources (`--no-worktree` for non-git dirs); request concise structured summaries and avoid pulling bulky raw files into Brain context.
```

所有档位共用的 Speed & Sharding 要点（节选）：

- **Mandatory `ligong batch` Sharding**：可自然拆分为多个独立仓库、模块或审查/分析角度时，不要塞进一个串行 `ligong run`；拆成并行分片，一次 `ligong batch --cwd <dir> --tasks-file <file>` 提交（默认不限并发，`--concurrency N` 仅在需要限流时传入）。
- **Pin Exact Coordinates**：每个 Spec 给出精确文件路径与符号/行号锚点、明确的目录/文件边界，以及一条可执行的验证命令；批量检查要求 Worker 在单次脚本里聚合完成。
- **Respect User Model Settings**：除非用户明确要求，否则不要传 `-m` / `--model` / `--reasoning-effort` 或 `--backend codex`。
- **Avoid Serial Chaining**：把“调查事实”和“生成交付物”合并进同一轮 Worker（或并行 `ligong batch` 分片）；所需事实/指标已经在 Brain 中时直接写最终综合，避免为同一份工作再冷启动第二个 Worker。
- **Stall Escalation**：若 Worker 卡住（`turns_completed == 0`）、偏离 Spec，或 1 次 `resume_hint` 重试后仍失败，立即收回 Brain 处理。
- **Review & Landing**：只读审查使用 `--read-only`，需要持久报告时加 `--output-dir`；人工修改或中断后先 `ligong review <task_id>` 刷新 diff；通过后 `ligong merge <task_id>`，放弃用 `ligong clean <task_id> --force`。

</details>

---

<a id="env"></a>
## ⚙️ 环境变量

模型 / 后端解析优先级：显式命令行参数 > 环境变量 > `~/.config/ligong/state.json` 持久化偏好 > 内置默认值。

| 变量名 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `QODER_DEFAULT_MODEL` | `Auto` | 默认 Qoder 模型（显式 `-m` 或 `ligong model` 可覆盖） |
| `QODER_DEFAULT_REASONING_EFFORT` | `auto` | 默认思考深度（`auto` 沿用模型原生自适应预算；可设 `none` / `low` / `medium` / `high` / `xhigh` / `max`） |
| `QODERCLI_BIN` | 自动探测 `PATH` / `~/.local/bin/qodercli` | 自定义 `qodercli` 可执行文件路径 |
| `LIGONG_DEFAULT_BACKEND` | `qoder` | 默认 Worker 后端（`qoder` / `codex`，命令行 `-b` 或 `ligong model -b` 可覆盖） |
| `CODEX_BIN` | 自动探测 `PATH` / `~/.local/bin/codex` | 自定义 `codex` CLI 路径（`--backend codex` 时生效） |
| `CODEX_HOME` | `~/.codex` | Codex 配置目录（只读沙箱按需挂载，扩展也用于读取会话） |
| `LIGONG_CODEX_MODEL` | 未设置（沿用 Codex 默认） | `--backend codex` 默认模型覆盖 |
| `LIGONG_CODEX_REASONING_EFFORT` | 未设置（沿用 Codex 默认） | `--backend codex` 默认思考深度覆盖 |
| `LIGONG_ALLOW_NESTED` | `0` | 默认禁止 Worker 递归套娃（子进程注入 `LIGONG_WORKER=1`，并屏蔽 `Agent,Skill`）；显式设 `1` 才允许嵌套 |
| `QODER_MCP_WORKTREE_ROOT` | `~/.cache/qoder-mcp/worktrees` | 隔离 worktree 统一存放根目录 |
| `LIGONG_IDLE_TIMEOUT` | `300` | 活性看门狗秒数（连续无进度事件才判卡死，`0` 关闭） |
| `LIGONG_MAX_RUNTIME` | `3600` | 单任务总时长安全上限秒数（`0` 不限） |
| `LIGONG_MAX_TURNS` | `240` | 单任务最大轮次上限（`--max-turns` 覆盖，`0` 关闭） |
| `LIGONG_NO_EDIT_TURNS` | `160` | 写任务连续零文件改动止损轮次（`--no-edit-turns` 覆盖；`0` 关闭；`--read-only` 跳过） |
| `LIGONG_RUNS_DIR` | `~/.cache/ligong/runs` | `progress.md` / `events.jsonl` / `meta.json` / `result.json` 落盘目录 |
| `LIGONG_STATE_FILE` | `$XDG_CONFIG_HOME/ligong/state.json` | 全局开关、档位与默认模型状态文件（未设 XDG 时为 `~/.config/ligong/state.json`） |
| `LIGONG_STATS_FILE` | `~/.cache/ligong/stats.jsonl` | 令牌与工作量遥测账本路径 |
| `LIGONG_MODELS_CACHE_FILE` | `~/.cache/ligong/models_cache.json` | VS Code 控制台模型目录本地缓存路径 |
| `LIGONG_TRACE` | `1` | 设为 `0` 不在进度/事件中保留提示词、工具参数与中间文本（最终结果、diff、stderr 与错误仍可能含敏感内容） |
| `LIGONG_QUIET` | `0` | 设为 `1` 全局关闭 `stderr` 实时进度心跳（等价 `-q`） |
| `LIGONG_DISABLE_BRAIN_CONTEXT` | `0` | 设为 `1` 关闭 Antigravity 本轮转录读取，`offload_hint` 回退为单任务估算口径 |
| `LIGONG_DISABLE_HOOKS` | `0` | 设为 `1` 临时静默所有运行时生命周期钩子（或 `ligong setup antigravity --no-hooks` 卸载） |
| `LIGONG_EXCLUDE_PATHS` | 未设置 | 冒号/逗号分隔的路径或目录名，匹配目录自动跳过运行时钩子提醒 |
| `LIGONG_OUTPUT_DIR` | 仅沙箱内注入 | `--read-only --output-dir` 时指向宿主报告目录，供 Worker 写入持久产物 |
| `LIGONG_WORKER` / `LIGONG_WORKER_BACKEND` / `LIGONG_NESTING_DEPTH` | 由 Ligong 注入 | Worker 子进程的递归保护标记；不要手动设置 |

---

## 📂 项目结构

```text
ligong-qoder-mcp/
├── .github/workflows/
│   ├── ci.yml               # CI：Python 3.10/3.13 测试、Ruff、VS Code 扩展测试与 VSIX 校验
│   └── release.yml          # Release：校验版本一致，产出 wheel/sdist/VSIX 与 SHA256SUMS
├── LICENSE                  # MIT
├── pyproject.toml           # 项目元数据与 ligong / ligong-mcp / ligong-hook 入口
├── README.md                # 中文文档（默认）
├── README.en.md             # English documentation
├── assets/
│   ├── logo.svg
│   ├── console-overview.png # VS Code 控制台总览截图（2x）
│   └── console-stream.png   # 实时事件流与模型分布截图（2x）
├── vscode-ligong/           # 零依赖 VS Code / Cursor / Windsurf 状态栏胶囊与侧边栏控制台
│   ├── README.md
│   ├── package.json         # 扩展清单（v0.2.0）与命令/配置贡献
│   ├── scripts/package_vsix.py
│   ├── media/               # 图标与侧边栏图标
│   ├── src/                 # extension.js / state.js / studioHtml.js
│   └── test/state.test.js   # Node 内置测试：快照、待处理工作树去重、控制台渲染
├── benchmarks/
│   ├── model_arena.py       # 四维模型竞技场（修复 / 对抗审查 / 算法合成 / 流式协议）
│   ├── real_eval.py         # 3 场景端到端 Worker 评测脚本
│   ├── live_brain_tokens.py # 主脑真实计费 Token 配对对照基准
│   └── ...
├── src/ligong/
│   ├── __init__.py
│   ├── backends/            # 可插拔 Worker 后端适配（qoder / codex，统一命令、事件与只读挂载）
│   ├── cli.py               # CLI：run/start/wait/status/watch/jobs/stop/prune/batch/review/merge/clean/models/model/doctor/setup/on/off/mode/stats
│   ├── config.py            # 模型、超时、权限、状态文件与 bwrap 只读沙箱命令构造
│   ├── engine.py            # 子进程执行、活性看门狗、防空转/轮次上限与优雅终止
│   ├── events.py            # stream-json 解析、errors[] / raw_stdout_tail / 诊断提取
│   ├── git_ops.py           # worktree 隔离、差异快照、安全合并与冲突回滚
│   ├── hooks.py             # 生命周期钩子：子代理拦截、分档防抖提醒、徽标漂移与大上下文提示
│   ├── jobs.py              # 后台任务、增量 progress/events 落盘、优雅停止与旧记录清理
│   ├── processes.py         # 独立后台任务身份核验与强制终止
│   ├── server.py            # 任务调度与 11 个 MCP 工具
│   ├── setup.py             # 幂等多主脑安装器（antigravity / codex / claude / vscode）与规则渲染
│   ├── stats.py             # 令牌估算、账本、节省口径与主脑转录对比
│   └── tasks.py             # 任务状态、结果结构、恢复提示与元数据
└── tests/                   # 离线单测与真实临时 Git 仓库集成测试
```

---

## 🧪 本地测试与模型竞技场

```bash
# Python 单测与集成测试（含 watchdog、诊断、setup、stats、git worktree 等）
uv run python -W error::SyntaxWarning -m unittest discover -s tests -v

# VS Code 控制台与状态快照测试
(cd vscode-ligong && npm test)

# 校验四维模型评测判分器（零网络开销）
uv run python benchmarks/model_arena.py --self-check

# 对指定或全部 Worker 模型跑四维能力 + 速度横评（断点续跑，生成 LEADERBOARD.md）
uv run python benchmarks/model_arena.py --models Auto Fast DeepSeek-Flash Qwen4-Max \
  --effort auto --concurrency 6 --output-dir /tmp/arena-out
```

> [!NOTE]
> 集成测试使用临时目录创建真实 Git 仓库，验证 worktree 隔离、差异快照、自动提交合并与冲突 `git merge --abort`，不会触碰你的真实仓库。`benchmarks/model_arena.py` 默认 `--concurrency 6`、`--timeout 210`、`--effort auto`，支持 `--models all` 与 `--self-check`。

---

<div align="center">
<sub>MIT License · 让聪明的主脑只做聪明的事。</sub>
</div>
