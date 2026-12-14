<div align="center">

<img src="assets/logo.svg" alt="Ligong Logo" width="84" height="84" />

# ligong-qoder-mcp

**主模型负责规划和验收，Ligong 调用本地 `qodercli` 并行执行任务。**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-2.x-6B4FBB?logo=anthropic&logoColor=white)](https://modelcontextprotocol.io/)
[![uv](https://img.shields.io/badge/Package_Manager-uv-DE5FE9?logo=astral&logoColor=white)](https://docs.astral.sh/uv/)
[![CI](https://github.com/qianxunslimg/ligong-qoder-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/qianxunslimg/ligong-qoder-mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-10B981)](LICENSE)
[![Default Model](https://img.shields.io/badge/Default-Qwen4--Max_(max)-2563EB)](#-环境变量)

[核心痛点](#-为什么需要-ligong) •
[架构流程](#-架构与工作流) •
[快速开始](#-快速开始) •
[CLI 命令](#-cli-使用指南) •
[MCP 模式](#-mcp-server-模式) •
[多大脑支持矩阵](#-多大脑支持矩阵) •
[大脑接入](#-接入-antigravity--其他大脑)

</div>

---

## 🧪 真实 Worker 端到端实测｜耗时、并发重叠与交付质量

以下为基于 [`benchmarks/real_eval.py`](benchmarks/real_eval.py) 在临时目录执行真实 **`Qwen4-Max (max)`** Worker 的 3 组端到端任务记录（验证隔离 worktree 合并、只读沙箱并发执行与自动化隐藏验收）：

| 真实场景 | 执行方式 | Worker 耗时与并发 | 客观完成质量（自动化验收） |
| :--- | :--- | :---: | :--- |
| **A. 多文件功能开发 + 单测**<br/>新增线程安全令牌桶限流器并接入网关 | `ligong run`<br/>隔离 worktree + `merge` | **106.9s**<br/><sub>Worker 执行 11 轮，大脑仅等待 1 次</sub> | ✅ **100% 通过**<br/>原有与新增单测全绿、**4/4 隐藏验收测试**（含 30 线程竞态）通过、零冲突 `merge` |
| **B. 3 模块并发只读 Bug 审查**<br/>3 个模块共埋入 6 个隐蔽功能/安全/数值 Bug | `ligong batch`<br/>`--concurrency 3 --read-only` | **48.0s**<br/><sub>3 路 Worker 耗时之和 98.3s，并发重叠比 **`2.05×`**</sub> | ✅ **历史人工核对 6/6 命中**（2026-12-14）<br/>审查报告全部指出过期校验失效、索引误清、路径穿越、配额绕过、分位数越界、滑动窗口漏减；只读沙箱**零文件改动** |
| **C. 2,400 行故障日志 + 指标根因分析**<br/>多服务级联超时 + 内存泄漏定位 | `ligong run`<br/>`--read-only --output-dir` | **52.2s**<br/><sub>Worker 执行 6 轮，输出结构化报告</sub> | ✅ **历史人工核对一致**（2026-12-14）<br/>`report.md` 准确给出 30 次连接池耗尽、峰值 **2,540 ms**、20 次级联 504、窗口 32–37 分、内存泄漏 210→652.5 MB |

> [!NOTE]
> **关于统计口径的透明说明**：
> - 上表记录的是 2026-12-14 真实 Worker 端到端执行耗时、并发重叠比与验收结果，未包含与主模型（Brain）同题直做的配对账单对照组，因此这里**不宣称具体百分比的“大脑 Token 节省”**。
> - **什么时候适合委派？** 几行小改、一条 `grep` 就能解决的轻量任务请直接让大脑自己做（启动 Worker 的固定开销会抵消收益）；涉及**多文件功能开发、多模块并发审查、大体积日志分析或反复跑测修改**时，委派给独立 Worker 既能通过 `ligong batch` 并发提速，也能把中间读写与试错留在隔离进程内。
> - 如需对主模型真实计费 Token 做配对对照测试（含小任务边界验证），请运行 [`benchmarks/live_brain_tokens.py`](benchmarks/live_brain_tokens.py)。

<details>
<summary>🧪 复现方法与评分机制</summary>

- **场景验收脚本**：[`benchmarks/real_eval.py`](benchmarks/real_eval.py) 会在临时目录构建 6 模块 Python 服务仓库与 2,400 行故障数据集，调用真实 `ligong run` / `ligong batch` / `ligong merge` 执行，并分别通过隐藏单测（场景 A）、按模块结构化 JSON `findings`（校验符号名、精确行号区间与严重度，场景 B）以及严格结构化 JSON 字段等值校验（`summary.json` 或围栏 JSON，场景 C）自动判定质量。注：上表 2026-12-14 场景 B/C 记录早于脚本升级为强制 JSON 输出（原 Markdown 审查报告与 `report.md` 结论已人工核对一致），重新运行新版脚本将按严格 JSON 结构自动验收。
- **配对计费对照**：[`benchmarks/live_brain_tokens.py`](benchmarks/live_brain_tokens.py) 通过真实 `codex exec --json` 采集主模型 `turn.completed.usage`，对比全量直读、过滤直读与委派 Ligong 的实际主模型账单 Token。

```bash
# 重新跑一遍真实 3 场景端到端实测（需要本机已登录 qodercli）
uv run --script benchmarks/real_eval.py
```

</details>

## 💡 为什么需要 Ligong？

当你手上有**贵但聪明的主力大脑**（如 Gemini 4 Neon / Claude / GPT），同时公司又配了**免费/高配额的 `qodercli`**，最理想的工程模式是 **Architect（大脑规划 + 审查）+ Ligong（力工写代码 + 跑测试）**。

但直接裸用 `qodercli` 或普通 MCP 封装往往踩坑无数：

| 痛点 | 传统做法 / 裸调 MCP | ⚡ Ligong 方案 |
| :--- | :--- | :--- |
| **烧大脑额度** | 设 `schedule` 定时闹钟反复查岗，每 1~2 分钟重传全上下文空转 | **主模型无需定时查进度**。宿主支持后台完成通知时，主模型可等任务结束再验收。 |
| **MCP 3 分钟超时** | 同步 MCP 调用超过 180s 直接 `context deadline exceeded` | CLI 无 180s 限制；MCP 模式内置 `asyncio.shield` 防超时 + `wait_qoder_task` 无缝接力 |
| **大任务串行慢** | 20+ 文件单路啃 30 轮直接超时，且吐空白错误不知卡在哪 | **`ligong batch` 单命令多路并发**（内部 `asyncio` 并行，全部完结仅唤醒大脑 1 次） |
| **黑盒排错** | `-o json` 只有结束才刷新 stdout，超时返回一片空白 | **实时 `stream-json` 追踪**：随时掌握 `turns_completed`、`last_activity`、`session_id` 与 `resume_hint` |
| **启动卡顿** | `qodercli` 自动加载外部 Office/Context MCP 插件拖慢启动 | 默认 **`--strict-mcp-config`** 秒级冷启动，保留全部原生代码读写与终端工具 |
| **污染主工作区** | 力工直接在当前分支乱改，难回滚 | **独立 Git Worktree 隔离** + `ligong merge` 安全合并（遇冲突自动 `git merge --abort`） |

---

## 🧭 架构与工作流

### 总体协作流程

```mermaid
flowchart LR
    U["👤 开发者提出需求"] --> B["🧠 主力大脑<br/>(Gemini / Claude / GPT)"]
    B -->|"小改动 / 问答"| B
    B -->|"拆解 Spec & 验收命令"| C{"⚡ ligong CLI"}

    C -->|"单任务 (≤6 文件)"| R["ligong run<br/>独立 Worktree"]
    C -->|"大任务 (>6 文件 / 大 PR)"| BA["ligong batch<br/>单命令并发 2~4 路"]

    R --> Q1["⚙️ qodercli (stream-json)<br/>Qwen4-Max · max"]
    BA --> Q2["⚙️ Worker A (Worktree / 只读)"]
    BA --> Q3["⚙️ Worker B (Worktree / 只读)"]
    BA --> Q4["⚙️ Worker C (测试 / 复现)"]

    Q1 --> AGG["📦 汇总结构化 JSON<br/>result · session_id · git_diff"]
    Q2 --> AGG
    Q3 --> AGG
    Q4 --> AGG

    AGG -->|"OS 进程退出 · 仅唤醒 1 次"| REV["🔍 大脑审查 Diff 与测试结果"]
    REV -->|"✅ 验收通过"| M["🔀 ligong merge<br/>自动提交 · 合并 · 清理"]
    REV -->|"🛠️ 局部返工"| RES["🔄 ligong run -r session_id<br/>原会话续修"]
    REV -->|"🗑️ 放弃改动"| CL["🧹 ligong clean<br/>强制清理 Worktree"]
```

### 零轮询时序（省额度原理）

```mermaid
sequenceDiagram
    participant Brain as 🧠 主力大脑 (Antigravity)
    participant Ligong as ⚡ ligong batch / run
    participant Qoder as ⚙️ qodercli (Qwen4-Max)

    Brain->>Ligong: 1. 下发任务 Spec (后台执行，立即结束本轮)
    Note over Brain: 💤 大脑休眠：0 轮询 / 0 定时闹钟 / 0 额度消耗
    par 内部并发执行
        Ligong->>Qoder: 启动 Worker 1 (stream-json + --strict-mcp-config)
        Ligong->>Qoder: 启动 Worker 2 (stream-json + --strict-mcp-config)
    end
    Qoder-->>Ligong: 实时流式事件 (session_id / turns / tool_use / result)
    Ligong->>Ligong: 采集 git status + git diff + 未跟踪文本文件预览
    Ligong-->>Brain: 2. 进程退出，一次性返回聚合 JSON
    Brain->>Ligong: 3. 审查通过 → ligong merge 一键合并清理
```

---

## ✨ 核心特性

- ⚡ **极速冷启动**：默认 `--strict-mcp-config`，自动屏蔽 Qoder 外部 Office/插件 MCP，启动零阻塞，完整保留 `Read`/`Edit`/`Write`/`Bash`/`Grep`/`Glob` 等原生工具。
- 📡 **实时 `stream-json` 追踪 + 超时保现场**：实时提取 `session_id`、`turns_completed`、`last_activity`；即使撞到超时也会保留已跑轮次、`partial_text`、`git_diff` 与一键续跑命令 `resume_hint`。
- 🔀 **单命令多路并发 (`ligong batch`)**：一个 JSON 清单即可同时跑多个隔离 Qoder 子进程，全部结束后只唤醒大脑一次。
- 🌿 **Git Worktree 安全隔离**：所有 worktree 统一托管在 `~/.cache/qoder-mcp/worktrees/`，绝不污染主仓库 `git status`；内置未跟踪文本文件 diff 预览（自动跳过二进制文件）。
- 🛡️ **合并校验与冲突回滚**。记录任务起点、目标分支和工作树。验收差异覆盖 Worker 自行提交的代码和未提交改动。合并前复核文件快照，发现变化即拒绝合并。冲突时尝试回滚，返回 `aborted` 或 `abort_error`。
- 🔌 **双模运行**：同时提供零轮询 **`ligong` CLI** 与标准 **`ligong-mcp` Server**（基于官方 `mcp 2.x`）。

---

## 🚀 快速开始

### 前置条件

- Python `>= 3.10` & [`uv`](https://docs.astral.sh/uv/)
- 本地已安装并登录 [`qodercli`](https://qoder.com/)（建议 `>= 1.0.47`）
- 只读审查需要 Linux、Bubblewrap（`bwrap`）和可用的用户命名空间。

### 安装与配置全局命令

```bash
git clone git@github.com:qianxunslimg/ligong-qoder-mcp.git
cd ligong-qoder-mcp
uv sync

# 软链到 PATH，任意目录直接敲 ligong
ln -sf "$PWD/.venv/bin/ligong" ~/.local/bin/ligong
```

### 一键自检

```bash
ligong doctor
```

正常输出示例：

```json
{
  "ok": true,
  "qodercli_bin": "/home/user/.local/bin/qodercli",
  "qodercli_version": "1.0.47",
  "default_model": "Qwen4-Max",
  "default_reasoning_effort": "max",
  "error": null
}
```

---

## 🛠️ CLI 使用指南

### 1. 查看账号可用模型

```bash
ligong models
```

### 2. 单任务派发 (`ligong run`)

```bash
# ✍️ 写代码模式：默认自动建隔离 worktree + qoder 后端 (Qwen4-Max + max 推理)
ligong run --cwd /path/to/repo --worktree-name feat-auth \
  "在 src/auth.py 实现 JWT 校验并补全单测，完成后运行 pytest 验证"

# 🧠 切换 Codex 当力工（复用同一套 worktree / 看门狗 / 进度流 / 只读沙箱 / merge；batch 支持逐项混编）
ligong run --backend codex --cwd /path/to/repo --read-only \
  "深度审查当前改动中的并发与边界条件问题"

# 📖 只读审查。将宿主文件系统以只读方式提供给 Worker
ligong run --cwd /path/to/repo --read-only \
  "基于 git diff main..HEAD 做代码审查并输出分级问题清单"

# 📄 长 Spec 文件输入
ligong run --cwd /path/to/repo --worktree-name refactor-db -f /tmp/spec.md

# 🔄 原会话续修（保留上一轮上下文）
ligong run --cwd <worktree_path> --no-worktree -r <session_id> \
  "修复 Review 中指出的边界条件并重跑单测"
```

> [!IMPORTANT]
> 默认需要 Git 仓库并创建独立工作树。探测失败时会停止。`--no-worktree` 允许直接写入原目录，适用于非 Git 输出任务和已有工作树的续修。普通原目录中原本就有改动的文件会从自动差异预览中排除，请留意 `preexisting_files_excluded` 并手动核对这些文件。
>
> `--read-only` 跳过工作树和差异采集。每个任务使用独立的内存目录作为 `HOME` 和 `/tmp`，按需只读挂载现有 Qoder 登录和安装配置。临时日志和会话随任务退出消失，无法依赖 `-r` 在下次任务中恢复。宿主项目保持只读。该模式不限制网络访问，也不隐藏宿主机其他可读文件。Bubblewrap 不可用时会停止执行。

需要在宿主机保存报告时，把一个项目外的专用空目录传给 `--output-dir`。程序会创建缺失的目录，并将绝对路径通过 `LIGONG_OUTPUT_DIR` 告知 Worker。直接写入沙箱的 `/tmp` 只适合存放临时文件。

```bash
report_dir="$(mktemp -d)"
ligong run --cwd /path/to/repo --read-only --output-dir "$report_dir" \
  '审查代码，并在 $LIGONG_OUTPUT_DIR 下生成 review.md'
```

批处理可以为每个只读任务分别设置 `"read_only": true` 和 `"output_dir"`。MCP 的单任务工具同样支持这两个参数。

> [!TIP]
> 执行器要求进程正常退出，并收到有效的 `stream-json` 最终 `result` 事件。只打印启动信息、普通文本或只返回中间步骤的进程会被标为失败。
>
> **活性看门狗 + 零浪费落盘**：Ligong 默认采用**基于进展的活性看门狗**（`--idle-timeout 300`，连续 5 分钟没有可识别的进度事件才判定卡死）+ 宽松总上限（`--max-runtime 3600`，`0` 为不限），到达总上限仍会终止任务。每轮进展实时写入 `~/.cache/ligong/runs/<task_id>/progress.md`，中断时按 `SIGINT → SIGTERM → SIGKILL` 优雅退出并自动给出安全接力指令。

### 3. 持久化后台任务 (`ligong start` / `wait` / `status` / `jobs` / `stop`)

对于超长重任务，如果担心外层客户端 Shell 超时断连，可直接启动**脱离 Shell 的持久化后台任务**：

```bash
# 🚀 立即在后台脱离启动，返回 task_id 与 progress_file
ligong start --cwd /path/to/repo --worktree-name big-refactor -f /tmp/spec.md

# 👀 随时查看实时轮次、idle 秒数与进展尾部（不阻塞）
ligong status <task_id>

# ⏳ 阻塞等待直到任务完成并输出完整 JSON（等待期间在 stderr 实时刷 1 行进度；支持 --wait-seconds 分段等待，不会杀死后台任务）
ligong wait <task_id>

# 📺 终端实时围观：自动跟踪当前运行中的所有任务（含 batch 多路）的思考链与工具调用流；无运行任务时回放最近一次
ligong watch
ligong watch <task_id>

# 📋 列出最近任务 / 🛑 优雅停止任务
ligong jobs --limit 20
ligong stop <task_id>

# 独立后台任务失去响应时，先请求正常停止，5 秒后才尝试强制终止
ligong stop <task_id> --force

# 预览 30 天前结束的成功任务，确认列表后加 --apply 才会删除本地任务记录
ligong prune --days 30
```

> [!NOTE]
> `stop` 写入单个任务的停止请求，由所属执行器回收子进程。收到 `stopping` 表示请求已提交，可用 `wait` 确认最终状态。Linux 上的 `--force` 仅适用于 `start` 创建的独立后台任务。程序核对进程启动标识、所属用户、会话和任务目录，通过 pidfd 停止已核验的进程及子进程。共享进程、旧记录或身份不匹配时拒绝强制操作。强制终止可能丢失尚未写盘的内容。`prune` 跳过有未清理工作树、未知文件或仍在运行的记录，保留失败任务和统计账本。
>
> **告别黑盒**：`ligong run` / `batch` / `wait` 在运行期间会自动把每轮的思考摘要与工具调用以**极简单行**实时刷到 `stderr`（不污染 `stdout` 的结构化 JSON，可用 `-q` / `LIGONG_QUIET=1` 静音），同时将完整思考链与轨迹落盘至 `progress.md` 和 `events.jsonl`。

### 4. 多路并行批处理 (`ligong batch`)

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
ligong batch --cwd /path/to/repo --tasks-file /tmp/tasks.json --concurrency 4
```

### 5. 重新验收、合并与清理

同一个托管工作树只允许一个 Ligong 写任务。运行中的任务持有跨进程文件锁，其他任务从子目录或用 `--no-worktree` 进入也不能抢占。重新验收、合并和清理同样检查该锁。续修成功启动后，后续操作使用新任务 ID。

如果手动改过工作树，或者想接管超时、失败、取消任务留下的成果，先运行下面的命令。它在本地生成从任务起点到当前文件的完整差异并记录新快照，无需调用模型。原任务状态保留在 `task_status` 和原始结果中。

```bash
ligong review <task_id>
```

检查返回的 `git_diff`、`git_diff_stat` 和测试结果后，再执行合并。再次修改文件会让快照失效。执行中的任务、已被后续任务接管的工作树、未解决的索引冲突都不能用重新验收绕过。

```bash
# ✅ 验收通过（推荐）：直接按 task_id 提交 worktree → 合并回主分支 → 清理临时分支
ligong merge <task_id>

# 🗑️ 放弃改动（推荐）：直接按 task_id 强制移除 worktree 并删掉临时分支
ligong clean <task_id> --force

# 也完全兼容显式路径参数（适合旧记录或脚本调用）
ligong merge --repo /path/to/repo \
  --worktree ~/.cache/qoder-mcp/worktrees/my-repo/feat-auth \
  --branch qoder/feat-auth
```

> [!TIP]
> `ligong run` / `batch` / `wait` 的终端 `stdout` 默认输出精简 JSON（自动省略 `null`/空字段以减少大脑 Token 消耗；落盘 `result.json` 仍保留 100% 全量字段，需要完整终端输出可加 `--full-json`）。`ligong doctor` 会同时检查 `qodercli`、`git` 与 `bwrap` 只读沙箱可用性。

合并前请检查完整差异，特别留意 `[truncated]`、二进制文件和新增文件。目标仓库必须干净且仍在任务启动时的分支上。工作树、分支或已审查的内容发生变化时，先重新核对，必要时在原工作树用 `--no-worktree` 续修。旧版本创建且缺少任务元数据的工作树需手工核对后通过 Git 处理。

### 6. 令牌与工作量遥测 (`ligong stats`)

Ligong 会把每次任务的令牌估算与工作量指标追加写入本地账本 `~/.cache/ligong/stats.jsonl`（可用 `LIGONG_STATS_FILE` 覆盖），并可与 Antigravity 大脑转录对比：

```bash
# 查看 Ligong 任务与大脑转录的令牌/工作量估算仪表盘
ligong stats

# 只看最近 7 天
ligong stats --days 7

# 输出 JSON（方便脚本消费）
ligong stats --json

# 只看某个大脑
ligong stats --brain codex
ligong stats --brain antigravity
ligong stats --brain all

# 跳过大脑转录对比（等价于 --brain none）
ligong stats --no-brain

# 指定统计账本文件
ligong stats --stats-file /path/to/stats.jsonl
```

> [!NOTE]
> Worker 报告值可能为零。Ligong 的字符估算、上下文占用和 Codex 会话累计计数各有不同含义，直接相减无法得到节省量。按天查询时优先使用事件时间和窗口内增量，缺少时间戳的旧记录回退到文件修改时间。

---

## 🔌 MCP Server 模式

如果你希望在 **Claude Desktop / Cursor / Zed** 等仅支持 MCP 的客户端里使用，仓库内置完整的 `ligong-mcp` 标准 stdio 服务：

```json
{
  "mcpServers": {
    "ligong": {
      "command": "/abs/path/to/ligong-qoder-mcp/.venv/bin/ligong-mcp",
      "env": {
        "QODERCLI_BIN": "/home/user/.local/bin/qodercli",
        "QODER_DEFAULT_MODEL": "Qwen4-Max",
        "QODER_DEFAULT_REASONING_EFFORT": "max"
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
| `dispatch_to_qoder` | 派发任务（内置 120s 安全等待，防 180s MCP 超时，超时自动转后台不杀进程） |
| `run_qoder_batch` | 单命令并行派发多个任务（内置并发信号量与安全等待，未完成返回 `status='running'` + `next_action`） |
| `wait_qoder_task` | 继续阻塞等待后台任务完成并返回完整结果与 `git_diff` |
| `start_qoder_task` | 立即后台起跑任务（便于并行多开） |
| `get_qoder_task` | 查询任务实时进度（`turns_completed`、`last_activity`）或最终结果 |
| `list_qoder_tasks` | 查看当前 MCP 会话内的全部任务 |
| `cancel_qoder_task` | 终止运行中的后台任务 |
| `review_qoder_worktree` | 按任务 ID 重新生成完整差异和合并快照，不调用模型 |
| `merge_qoder_worktree` | 自动提交、合并回主分支并清理 worktree（冲突自动回滚） |
| `cleanup_qoder_worktree` | 移除 worktree（可选删除临时分支） |

</details>

---

## 🧠 多大脑支持矩阵

`ligong setup <brain>` 一条命令即可把 Ligong 工作流接入不同大脑；规则文件只更新 `<!-- QODER_WORKER_START/END -->` 标记块，配套的 `qoder-worker/SKILL.md` 会整体刷新。已有手工配置的 Ligong MCP 条目会保留。

| 大脑 | 安装命令 | 写入内容 | 统计 |
| :--- | :--- | :--- | :--- |
| **Antigravity** | `ligong setup antigravity` | `~/.gemini/GEMINI.md`（零轮询规则）+ `~/.gemini/config/skills/qoder-worker/SKILL.md` | `ligong stats --brain antigravity` |
| **VS Code Codex / Codex CLI** | `ligong setup codex`<br/>`ligong setup codex --with-mcp` | `~/.codex/AGENTS.md`（自动分流规则）+ `~/.codex/skills/qoder-worker/SKILL.md`（`--with-mcp` 额外把 `[mcp_servers.ligong]` 写入 `~/.codex/config.toml`） | `ligong stats --brain codex` |
| **Claude Code** | `ligong setup claude` | `~/.claude/CLAUDE.md`（委派规则） | — |

预览改动（不写盘）：`ligong setup codex --with-mcp --dry-run`

查看所有大脑：`ligong stats --brain all`（默认）

---

## 🤖 接入 Antigravity / 其他大脑

> [!TIP]
> 在 **Antigravity** 中，推荐直接在全局规则 `~/.gemini/GEMINI.md` 中配置 **CLI 零轮询模式**（无需在 `mcp_config.json` 中重复挂载），避免 MCP 180s 超时与双路径干扰。

<details>
<summary>📝 推荐写入 <code>~/.gemini/GEMINI.md</code> 的自动分流规则</summary>

```markdown
## Ligong (Qoder Worker) Auto-Delegation

- **Handle directly**: pure Q&A, quick lookups, architecture planning, root-cause debugging, and small edits (1–2 files or ≤30 lines).
- **Auto-delegate via `ligong` CLI (`Qwen4-Max` + `max`)**: new features, multi-file refactoring, tests, batch edits, PR reviews, AND mechanical/low-complexity non-code heavy work (log/data analysis, report merging, doc updates, bulk file cleanup, scripts — use `--no-worktree` for non-git dirs).
- **Prefer `ligong` over built-in subagents**: always use `ligong run` / `ligong batch` instead of spawning built-in subagents so heavy work burns Qoder quota instead of Brain quota.
- **Rules**:
  1. Split >6 files or large PR reviews upfront into 2–4 subtasks via ONE `ligong batch --cwd <repo> --tasks-file <file>`.
  2. For a single focused task, run `ligong run --cwd <repo> --worktree-name <slug> "<spec>"` in background (`WaitMsBeforeAsync=500`).
  3. NEVER use `schedule` timers or polling loops — let OS background-task completion wake you ONCE.
  4. Use `--read-only` for reviews. Pass `--output-dir` for a persistent report outside the project.
  5. After manual edits or an interrupted task, use `ligong review <task_id>` and inspect the new diff before merging.
```

</details>

---

## ⚙️ 环境变量

| 变量名 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `QODER_DEFAULT_MODEL` | `Qwen4-Max` | 默认调用的 Qoder 模型（显式传 `-m` 可覆盖） |
| `QODER_DEFAULT_REASONING_EFFORT` | `max` | 默认思考深度（如 `low` / `medium` / `high` / `xhigh` / `max`，置空则不传） |
| `QODERCLI_BIN` | 自动探测 `PATH` / `~/.local/bin/qodercli` | 自定义 `qodercli` 可执行文件路径 |
| `LIGONG_DEFAULT_BACKEND` | `qoder` | 默认 Worker 后端（支持 `qoder` / `codex`，命令行 `-b` / `--backend` 可覆盖；`batch` 支持逐项混编） |
| `CODEX_BIN` | 自动探测 `PATH` / `~/.local/bin/codex` | 自定义 `codex` CLI 路径（使用 `--backend codex` 时生效） |
| `LIGONG_CODEX_MODEL` | 未设置（沿用 Codex 默认） | `--backend codex` 默认模型覆盖 |
| `LIGONG_CODEX_REASONING_EFFORT` | 未设置（沿用 Codex 默认） | `--backend codex` 默认思考深度覆盖 |
| `LIGONG_ALLOW_NESTED` | `0` | Worker 子进程默认注入 `LIGONG_WORKER=1` 禁止递归套娃；仅显式设 `1` 允许嵌套 |
| `QODER_MCP_WORKTREE_ROOT` | `~/.cache/qoder-mcp/worktrees` | 隔离 worktree 的统一存放根目录 |
| `LIGONG_IDLE_TIMEOUT` | `300` | 活性看门狗秒数（连续无新事件才判卡死，`0` = 关闭） |
| `LIGONG_MAX_RUNTIME` | `3600` | 单任务总时长安全上限秒数（`0` = 不限） |
| `LIGONG_RUNS_DIR` | `~/.cache/ligong/runs` | 每次运行的实时进度 `progress.md` / `events.jsonl` / `meta.json` / `result.json` 落盘目录 |
| `LIGONG_TRACE` | `1` | 设为 `0` 不在进度和事件中保留提示词、工具参数及中间文本。最终结果、文件差异、stderr 和错误仍可能包含敏感内容，分享前请检查。 |
| `LIGONG_QUIET` | `0` | 设为 `1` 可全局关闭 `stderr` 实时进度心跳（等价于 `-q` / `--quiet`） |

---

## 📂 项目结构

```text
ligong-qoder-mcp/
├── .github/workflows/ci.yml # GitHub Actions CI（Python 3.10 + 3.13 测试、Ruff 与打包检查）
├── LICENSE                  # MIT 开源协议
├── pyproject.toml           # 项目元数据与 ligong / ligong-mcp 入口
├── README.md                # 项目文档
├── assets/
│   └── logo.svg             # 矢量项目 Logo
├── benchmarks/
│   ├── real_eval.py         # 真实 3 场景端到端 Worker 评测脚本（耗时 / 并发重叠 / 结构化质量验收）
│   └── live_brain_tokens.py # 主模型真实计费 Token 配对对照基准与复核脚本
├── src/ligong/
│   ├── __init__.py
│   ├── backends/            # 可插拔 Worker 后端适配层（qoder / codex，统一命令构建、事件流与只读挂载）
│   ├── cli.py               # 零轮询 CLI (run / start / status / wait / jobs / stop / prune / batch / review / merge / clean / models / doctor / stats / setup)
│   ├── jobs.py              # 增量进度落盘、持久化后台任务状态检查与优雅停机
│   ├── server.py            # CLI 与 MCP 共用的任务调度、结果发布及 MCP 工具
│   ├── config.py            # 模型、超时、权限及只读运行配置
│   ├── engine.py            # 子进程、输出收集、超时和终止
│   ├── processes.py         # 独立任务身份核验和强制停止
│   ├── events.py            # stream-json 事件解析
│   ├── tasks.py             # 任务状态、恢复提示与元数据
│   ├── setup.py             # 幂等多大脑安装器 (antigravity / codex / claude)
│   ├── stats.py             # 令牌估算、账本持久化、工作量汇总与仪表盘
│   └── git_ops.py           # Worktree 隔离、未跟踪文件 diff 预览、安全合并回滚
└── tests/
    ├── test_server.py       # CLI 参数、事件和 MCP 注册
    ├── test_watchdog_and_jobs.py  # 看门狗、优雅停机与后台任务
    ├── test_regressions.py  # 验收、隔离、进程回收与配置回归
    ├── test_setup.py        # 多大脑安装器幂等性与 dry-run 单测
    ├── test_stats.py        # 令牌估算、账本读写、汇总与大脑转录解析单测
    └── test_git_ops.py      # 真实临时 Git 仓库异步集成测试（含冲突回滚）
```

---

## 🧪 本地测试

```bash
uv run python -m unittest discover -s tests -v
```

> [!NOTE]
> 集成测试使用 `tempfile.TemporaryDirectory` 在临时目录创建真实 Git 仓库验证 worktree、未跟踪文件 diff 预览、自动合并与冲突 `git merge --abort`，不会改动你的任何真实仓库。
