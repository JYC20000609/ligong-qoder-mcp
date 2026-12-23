<div align="center">

<img src="assets/logo.svg" alt="Ligong Logo" width="84" height="84" />

# ligong-qoder-mcp

**主模型负责规划与验收（Architect），Ligong 调用本地 Worker（默认 `qodercli`，支持可插拔 `codex` 后端）并行执行任务。**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-2.x-6B4FBB?logo=anthropic&logoColor=white)](https://modelcontextprotocol.io/)
[![uv](https://img.shields.io/badge/Package_Manager-uv-DE5FE9?logo=astral&logoColor=white)](https://docs.astral.sh/uv/)
[![CI](https://github.com/qianxunslimg/ligong-qoder-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/qianxunslimg/ligong-qoder-mcp/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/qianxunslimg/ligong-qoder-mcp?color=10B981)](https://github.com/qianxunslimg/ligong-qoder-mcp/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-10B981)](LICENSE)
[![Default Model](https://img.shields.io/badge/Default-Auto_(auto)-2563EB)](#-环境变量)

[核心痛点](#-为什么需要-ligong) •
[架构流程](#-架构与工作流) •
[快速开始](#-快速开始) •
[CLI 命令](#-cli-使用指南) •
[MCP 模式](#-mcp-server-模式) •
[多大脑接入](#-多大脑接入) •
[环境变量](#-环境变量)

</div>

---

## 🧪 真实配对实测（2026-12-15）｜大脑直做 vs 大脑 + Ligong

以下为基于 [`benchmarks/real_eval.py`](benchmarks/real_eval.py) 同一套 3 场景夹具、在完全隔离的独立会话中实测 **主模型（Gemini）直做** vs **主模型 + Ligong（`Qwen4-Max · max`）** 的真实宿主账单 Token（直接统计 `transcript.jsonl` 计费字段）与严格自动化验收结果：

| 真实场景 | 大脑 Fresh Token (`in+out`)<br/>直做 → +Ligong（实测净省） | 大脑 Output Token<br/>直做 → +Ligong（实测净省） | 端到端耗时<br/>直做 / +Ligong | 客观自动验收（新版严格校验）<br/>直做 / +Ligong |
| :--- | :---: | :---: | :---: | :--- |
| **A. 多文件功能开发 + 单测**<br/>新增线程安全限流器并接入网关 (`run` + `merge`) | `58,976` → `35,588`<br/>**省 39.7%** | `6,309` → `3,528`<br/>**省 44.1%** | `60.0s` / `146.0s`<br/><sub>Worker 11 轮 / 112.3s</sub> | ✅ **4/4** / ✅ **4/4**<br/><sub>含 30 线程竞态隐藏单测 + 零冲突 merge</sub> |
| **B. 3 模块并发只读 Bug 审查**<br/>300 行代码共埋入 6 个隐蔽 Bug (`batch -c 3`) | `56,033` → `41,497`<br/>**省 25.9%** | `5,619` → `3,383`<br/>**省 39.8%** | `43.0s` / `96.0s`<br/><sub>3 路并发 58.2s，重叠比 2.45×</sub> | ✅ **6/6** / ✅ **6/6**<br/><sub>严格 JSON `findings` 校验；只读零改动</sub> |
| **C. 2,400 行日志 + 指标根因分析**<br/>多服务级联超时 + 内存泄漏 (`--read-only --output-dir`) | `63,666` → `45,415`<br/>**省 28.7%** | `5,723` → `2,326`<br/>**省 59.4%** | `63.0s` / `118.0s`<br/><sub>Worker 6 轮 / 92.9s</sub> | ✅ **6/6** / ⚠️ **5/6**<br/><sub>精确指标 5/5 对齐，窗口按半开 `[32,38)` 报出</sub> |
| **三场景合计** | `178,675` → `122,500`<br/>**净省 31.4%** | `17,651` → `9,237`<br/>**净省 47.7%** | `166.0s` / `360.0s` | **16/16** / **15/16** |

> [!NOTE]
> **实测结论与选型边界（透明口径）**：
> - **省的是什么**：三场景实测主模型 **Fresh Token（非缓存输入 + 输出）平均省 31.4%**，最昂贵的 **Output Token 省 47.7%（单场景最高 59.4%）**；含系统提示词缓存重放在内的总 Token 合计净省 **13.0%**（`471,861` → `410,731`）。
> - **为什么小任务别委派**：每个会话存在固定编排步数与系统提示词缓存重放。例如场景 B 仅 ~300 行源码，直做 4 步即可读完，而委派走了 8 步（写任务清单 → 跑 `batch` → 整理结果），缓存读反而从 `36.5k` 增至 `129.8k`。因此**小改动 / 几百行内的轻活直接让大脑做**；体量越大、中间读写与反复跑测越重，委派省下的大脑额度越显著。
> - **耗时换额度**：本轮 `Qwen4-Max` 委派端到端耗时约为直做的 `1.9×～2.4×`，核心收益是用独立 Worker 额度换主力大脑的高价配额与上下文洁净度，而非追求比主模型更快。

<details>
<summary>🧪 复现方法与评分机制</summary>

- **场景验收脚本**：[`benchmarks/real_eval.py`](benchmarks/real_eval.py) 在临时目录构建 6 模块 Python 服务仓库与 2,400 行故障数据集，通过隐藏单测（场景 A）、按模块结构化 JSON `findings`（校验符号名、行号区间与严重度，场景 B）以及严格 JSON 字段等值校验（`summary.json`，场景 C）自动判定质量。
- **配对计费对照**：[`benchmarks/live_brain_tokens.py`](benchmarks/live_brain_tokens.py) 支持通过 `codex exec --json` 做配对计费对比；Antigravity（Gemini）宿主可直接通过隔离会话的 `transcript.jsonl` 统计真实 `input_tokens` / `output_tokens` / `cache_read_tokens`。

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

    R --> Q1["⚙️ qodercli (stream-json)<br/>Auto · auto"]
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

---

## 🚀 快速开始

### 前置条件

- Python `>= 3.10` & [`uv`](https://docs.astral.sh/uv/)
- 本地已安装并登录 [`qodercli`](https://qoder.com/)（建议 `>= 1.0.47`），或已登录 `codex` CLI（使用 `--backend codex` 时）
- 只读审查需要 Linux、Bubblewrap（`bwrap`）和可用的用户命名空间。

### 安装与自检

```bash
git clone git@github.com:qianxunslimg/ligong-qoder-mcp.git
cd ligong-qoder-mcp
uv sync

# 软链到 PATH，任意目录直接敲 ligong
ln -sf "$PWD/.venv/bin/ligong" ~/.local/bin/ligong

# 自检后端、git 与 bwrap 只读沙箱；查看账号可用模型
ligong doctor
ligong models
```

---

## 🛠️ CLI 使用指南

### 1. 单任务派发 (`ligong run`)

```bash
# ✍️ 写代码模式：默认自动建隔离 worktree + qoder 后端 (Auto 智能路由 + auto 自适应推理)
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

### 2. 持久化后台任务 (`ligong start` / `wait` / `status` / `watch` / `jobs` / `stop`)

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

### 3. 多路并行批处理 (`ligong batch`)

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
# 默认不限并发（--concurrency 0），所有独立任务一起并行拉起；需手动限流时传 --concurrency N
ligong batch --cwd /path/to/repo --tasks-file /tmp/tasks.json
```

### 4. 重新验收、合并与清理 (`ligong review` / `merge` / `clean`)

- **互斥锁与快照**：同一托管 worktree 同时只允许一个写任务；人工改过工作树或接管中断/超时任务前，先运行 `ligong review <task_id>`（纯本地生成最新 diff 与快照，不调用模型）。
- **合并与清理**：目标仓库须干净且仍在原分支，遇冲突自动 `git merge --abort`。

```bash
# 🔍 人工修改或中断后重新验收
ligong review <task_id>

# ✅ 验收通过（推荐）：按 task_id 提交 worktree → 合并回主分支 → 清理临时分支
ligong merge <task_id>

# 🗑️ 放弃改动（推荐）：按 task_id 强制移除 worktree 并删掉临时分支
ligong clean <task_id> --force
```

> [!TIP]
> `ligong run` / `batch` / `wait` 的终端 `stdout` 默认输出精简 JSON（自动省略 `null`/空字段以减少大脑 Token 消耗；落盘 `result.json` 仍保留 100% 全量字段，需要完整终端输出可加 `--full-json`）。任务完成后还会自动在 `usage.offload_hint`（及 `batch` 顶层 `offload_hint`）给出确定性节省提示——在 Antigravity 会话内自动读取当前 `transcript.jsonl` 本轮大脑消耗，计算 `本轮省 ~XXk tok (~XX%)`；独立终端下明确标为 `单任务省 ~XXk tok (~XX%)`。`ligong doctor` 会同时检查 `qodercli`、`codex`、`git` 与 `bwrap` 只读沙箱可用性。

### 5. 令牌与工作量遥测 (`ligong stats`)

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

## 🧠 多大脑接入

`ligong setup <brain>` 一条命令即可把 Architect / Worker 编排规则幂等接入不同大脑（仅更新 `<!-- QODER_WORKER_START/END -->` 标记块，不影响你的其他自定义规则；支持 `--dry-run` 预览）：

| 大脑 | 安装命令 | 写入内容 | 统计 |
| :--- | :--- | :--- | :--- |
| **Antigravity** | `ligong setup antigravity`<br/>`ligong setup antigravity --no-hooks` | `~/.gemini/GEMINI.md`（Phase 0 默认委派规则）+ `~/.gemini/config/skills/qoder-worker/SKILL.md` + `~/.gemini/config/plugins/ligong-orchestrator/`（`hooks.json` 运行时拦截内置子代理 & 防长会话失忆提醒） | `ligong stats --brain antigravity` |
| **VS Code Codex / Codex CLI** | `ligong setup codex`<br/>`ligong setup codex --with-mcp` | `~/.codex/AGENTS.md` + `~/.codex/skills/qoder-worker/SKILL.md`（`--with-mcp` 额外写入 `~/.codex/config.toml`） | `ligong stats --brain codex` |
| **Claude Code** | `ligong setup claude` | `~/.claude/CLAUDE.md` | — |
| **VS Code / Cursor 工坊面板** | `ligong setup vscode` | 零依赖打包并安装 `vscode-ligong` 状态栏胶囊与微缩工坊侧边栏（直切模型/推理强度、内嵌实时思考流、各模型账单详单、零终端弹窗） | 悬停 / 点击胶囊直达 |

### 全局开关、分工策略与默认模型切换

根据主模型剩余额度，可通过 CLI 或 VS Code 控制台顶部开关 + 3 档分工滑块（`主模型优先 | 均衡协作 | 力工优先`）随时按**职责角色边界**调整分工比例（一键同步更新所有大脑规则与运行时 Hook）：

| 档位 | 命令 | 职责分工（主模型 vs Ligong） |
| :--- | :--- | :--- |
| **已暂停** | `ligong off` | 100% 主模型直连，停用自动委派与运行时 Hook |
| **主模型优先（`heavy`）** | `ligong mode heavy` | 日常开发与文档由主模型直做，大日志与跨仓审计交 Ligong（编码重活省 ~30–45%） |
| **均衡协作（`balanced` · 默认）** | `ligong mode balanced` | 主模型负责方案、小改与验收，重开发与审计交 Ligong（编码重活省 ~50–65%） |
| **力工优先（`eco`）** | `ligong mode eco` | 主模型专注决策、定方案与看 Diff，重读写与长文档全交 Ligong（编码重活省 ~65–80%） |

```bash
ligong mode eco                   # 🔋 切到纯指挥官模式（最大化省大脑配额）
ligong mode balanced              # ⚖️ 切回默认均衡模式（架构/施工分离）
ligong mode heavy                 # ⚡ 切到仅重活模式（大脑额度充裕时追求丝滑直做）
ligong off / ligong on            # ⏸️ 暂停 / 恢复自动委派（保留上次所选档位）
ligong mode                       # 🔍 查看当前全局模式、档位与默认模型状态
ligong model Auto -e auto         # ⚙️ 切换默认力工模型与推理强度（持久化至 ~/.config/ligong/state.json）
ligong model --reset              # 🔄 恢复内置默认模型配置（Auto · auto）
```

<details>
<summary>📝 查看 <code>ligong setup antigravity</code> 写入的 Phase 0 编排规则与运行时 Hook</summary>

```markdown
## Ligong (`ligong` CLI) — Default-Delegate Orchestration

- **Default Bias: DELEGATE — Phase 0 Intent Gate** (classify every request BEFORE calling tools):
  1. **Direct (keep on Brain ONLY for these)**: single-file/known-line atomic edits, 1–2 fast lookups, clarifying ambiguous requirements, architecture trade-offs, tight interactive UI tweaks, and high-risk live/remote/browser operations.
  2. **Scouter (`MUST` delegate via `ligong run --read-only` / `ligong batch`)**: cross-module or multi-repo/branch audits, PR/codebase/config reviews, and large log/database/metric analysis (pass `--output-dir <empty_dir>` when writing persistent reports).
  3. **Builder (`MUST` delegate via `ligong run` / `ligong batch`)**: once spec & acceptance checks are clear, delegate multi-file implementation, refactoring, unit/integration test & CI/lint fix loops, verification scripts, and full report/doc drafting (`--no-worktree` for non-git dirs) — even if Brain already read the files during planning.
  4. **No Built-in Subagents**: NEVER spawn `invoke_subagent` (`research` / `self`) for code exploration, analysis, or implementation — always route to `ligong`.
```

同时自动安装原生插件钩子（`~/.gemini/config/plugins/ligong-orchestrator/hooks.json`）：
- **`PreToolUse` (`ligong-subagent-guard`)**：当主模型试图调用耗费主配额的内置 `invoke_subagent`（`research` / `self`）时自动拦截并引导改用 `ligong`（画图/浏览器代理不受影响）。
- **`PreInvocation` (`ligong-agent-usage-reminder`)**：长会话（≥40 步未用 `ligong`）首轮自动刷新 Phase-0 门禁；单轮内主模型连续自改 ≥3 个文件或连续执行 ≥5 步本地探索而未调 `ligong` 时，自动注入防抖提醒（小任务零触发、零干扰）。

</details>

---

## ⚙️ 环境变量

| 变量名 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `QODER_DEFAULT_MODEL` | `Auto` | 默认调用的 Qoder 模型（显式传 `-m` 可覆盖） |
| `QODER_DEFAULT_REASONING_EFFORT` | `auto` | 默认思考深度（`auto` 沿用模型原生自适应推理预算；显式设 `low` / `medium` / `high` / `xhigh` / `max` / `none` 可覆盖） |
| `QODERCLI_BIN` | 自动探测 `PATH` / `~/.local/bin/qodercli` | 自定义 `qodercli` 可执行文件路径 |
| `LIGONG_DEFAULT_BACKEND` | `qoder` | 默认 Worker 后端（支持 `qoder` / `codex`，命令行 `-b` / `--backend` 可覆盖；`batch` 支持逐项混编） |
| `CODEX_BIN` | 自动探测 `PATH` / `~/.local/bin/codex` | 自定义 `codex` CLI 路径（使用 `--backend codex` 时生效） |
| `LIGONG_CODEX_MODEL` | 未设置（沿用 Codex 默认） | `--backend codex` 默认模型覆盖 |
| `LIGONG_CODEX_REASONING_EFFORT` | 未设置（沿用 Codex 默认） | `--backend codex` 默认思考深度覆盖 |
| `LIGONG_ALLOW_NESTED` | `0` | Worker 子进程默认注入 `LIGONG_WORKER=1` 禁止递归套娃；仅显式设 `1` 允许嵌套 |
| `QODER_MCP_WORKTREE_ROOT` | `~/.cache/qoder-mcp/worktrees` | 隔离 worktree 的统一存放根目录 |
| `LIGONG_IDLE_TIMEOUT` | `300` | 活性看门狗秒数（连续无新事件才判卡死，`0` = 关闭） |
| `LIGONG_MAX_RUNTIME` | `3600` | 单任务总时长安全上限秒数（`0` = 不限） |
| `LIGONG_MAX_TURNS` | `240` | 单任务最大轮次安全上限（`--max-turns` 覆盖，`0` = 不限） |
| `LIGONG_NO_EDIT_TURNS` | `160` | 写任务防空转止损轮次：连续零文件改动达到该轮次自动中止并交回大脑（`--no-edit-turns` 覆盖，`0` = 关闭；`--read-only` 自动跳过） |
| `LIGONG_RUNS_DIR` | `~/.cache/ligong/runs` | 每次运行的实时进度 `progress.md` / `events.jsonl` / `meta.json` / `result.json` 落盘目录 |
| `LIGONG_TRACE` | `1` | 设为 `0` 不在进度和事件中保留提示词、工具参数及中间文本。最终结果、文件差异、stderr 和错误仍可能包含敏感内容，分享前请检查。 |
| `LIGONG_QUIET` | `0` | 设为 `1` 可全局关闭 `stderr` 实时进度心跳（等价于 `-q` / `--quiet`） |
| `LIGONG_DISABLE_BRAIN_CONTEXT` | `0` | 设为 `1` 关闭 Antigravity 本轮转录读取，`offload_hint` 回退为单任务估算口径 |
| `LIGONG_DISABLE_HOOKS` | `0` | 设为 `1` 临时静默所有运行时生命周期钩子（或用 `ligong setup antigravity --no-hooks` 卸载） |
| `LIGONG_EXCLUDE_PATHS` | 未设置 | 冒号/逗号分隔的路径或目录名列表，匹配的目录自动跳过运行时钩子提醒 |

---

## 📂 项目结构

```text
ligong-qoder-mcp/
├── .github/workflows/ci.yml # GitHub Actions CI（Python 3.10 + 3.13 测试、Ruff 与打包检查）
├── LICENSE                  # MIT 开源协议
├── pyproject.toml           # 项目元数据与 ligong / ligong-mcp / ligong-hook 入口
├── README.md                # 项目文档
├── assets/
│   └── logo.svg             # 矢量项目 Logo
├── vscode-ligong/           # 零依赖 VS Code / Cursor 状态栏胶囊插件（实时搬砖动画、悬停控制台、一键 ON/OFF）
├── benchmarks/
│   ├── model_arena.py       # 四维工业级模型竞技场（多文件并发修复 / 对抗审查防误报 / 10^12 稀疏区间 Fuzz / 1字节分片协议解析）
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
│   ├── hooks.py             # 原生生命周期钩子（PreToolUse 内置子代理拦截 + PreInvocation 防抖提醒）
│   ├── setup.py             # 幂等多大脑安装器 (antigravity / codex / claude)
│   ├── stats.py             # 令牌估算、账本持久化、工作量汇总与仪表盘
│   └── git_ops.py           # Worktree 隔离、未跟踪文件 diff 预览、安全合并回滚
└── tests/
    ├── test_backends.py     # 多后端适配、异步 MCP 隔离、权限持久化与评分器对抗单测
    ├── test_server.py       # CLI 参数、事件和 MCP 注册
    ├── test_watchdog_and_jobs.py  # 看门狗、优雅停机与后台任务
    ├── test_regressions.py  # 验收、隔离、进程回收与配置回归
    ├── test_hooks.py        # 生命周期钩子拦截、防抖提醒与路径排除单测
    ├── test_setup.py        # 多大脑安装器幂等性与 dry-run 单测
    ├── test_stats.py        # 令牌估算、整轮节省占比、账本读写与大脑转录解析单测
    ├── test_live_brain_tokens.py  # 主模型计费对照脚本与精简 JSON 兼容单测
    └── test_git_ops.py      # 真实临时 Git 仓库异步集成测试（含冲突回滚）
```

---

## 🧪 本地测试与模型竞技场

```bash
# 运行离线单测与集成测试套件
uv run python -m unittest discover -s tests -v

# 校验四维模型评测判分器（零网络开销）
uv run python benchmarks/model_arena.py --self-check

# 对指定或全部 Worker 模型运行四维能力 + 速度实测横评（断点续跑，自动生成 LEADERBOARD.md）
uv run python benchmarks/model_arena.py --models Auto Fast DeepSeek-Flash Qwen4-Max --concurrency 4
```

> [!NOTE]
> 集成测试使用 `tempfile.TemporaryDirectory` 在临时目录创建真实 Git 仓库验证 worktree、未跟踪文件 diff 预览、自动合并与冲突 `git merge --abort`，不会改动你的任何真实仓库。
