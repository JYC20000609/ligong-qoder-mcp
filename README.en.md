<div align="center">

<img src="assets/logo.svg" alt="Ligong Logo" width="84" height="84" />

# ligong-qoder-mcp

[简体中文](README.md) | [English](README.en.md)

**Your expensive Brain thinks and signs off; Ligong does the legwork.**

A zero-polling CLI + MCP Server that connects an expensive, smart Architect model with a local, practically free Worker (Ligong): `qodercli` by default, with a pluggable `codex` backend. Writes land in isolated git worktrees, heavy read-only work runs inside a `bwrap` sandbox, progress streams live, and a three-tier policy switches the split in one command.

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-2.x-6B4FBB?logo=anthropic&logoColor=white)](https://modelcontextprotocol.io/)
[![uv](https://img.shields.io/badge/Package_Manager-uv-DE5FE9?logo=astral&logoColor=white)](https://docs.astral.sh/uv/)
[![CI](https://github.com/qianxunslimg/ligong-qoder-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/qianxunslimg/ligong-qoder-mcp/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/qianxunslimg/ligong-qoder-mcp?color=10B981)](https://github.com/qianxunslimg/ligong-qoder-mcp/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-10B981)](LICENSE)
[![Default Model](https://img.shields.io/badge/Default-Auto_(auto)-2563EB)](#env)

[Quick Start](#quickstart) •
[Console](#console) •
[Profiles](#profiles) •
[Architecture](#architecture) •
[CLI](#cli) •
[MCP Server](#mcp) •
[Multi-Brain Setup](#multi-brain) •
[Environment](#env)

</div>

---

**Ligong (力工, “worker”) has no ambition to be an all-knowing AI. It has exactly one job: run errands for the Brain.**

- 🧠 **Architect (Brain)**: clarifies requirements, makes design calls, writes the spec, and reviews `git diff`.
- 🛠️ **Ligong (Worker)**: enters an isolated worktree, writes code, runs tests, digs through logs, and returns structured results plus a diff.
- 🎚️ **Three delegation profiles**: `heavy` (Brain-first) / `balanced` (default) / `eco` (Worker-first) — one command syncs every configured Brain rule, skill, and runtime hook.

---

<a id="quickstart"></a>
## 🚀 Three-Step Quick Start

**Prerequisites**: Python `>= 3.10`, [`uv`](https://docs.astral.sh/uv/), and a logged-in `qodercli` (or `codex` CLI). `--read-only` additionally needs Linux, Bubblewrap (`bwrap`), and working user namespaces.

```bash
# 1) Install and expose the CLI
git clone git@github.com:qianxunslimg/ligong-qoder-mcp.git
cd ligong-qoder-mcp && uv sync
ln -sf "$PWD/.venv/bin/ligong" ~/.local/bin/ligong

# 2) Wire up your Brain (pick antigravity / codex / claude / vscode; install as many as you like)
ligong setup antigravity      # or: ligong setup codex / claude / vscode
ligong doctor                 # check qodercli, codex, git, and the bwrap read-only sandbox
ligong models                 # list models available to your account

# 3) Dispatch a job; review the diff and land or discard it
ligong run --cwd /path/to/repo --worktree-name feat-auth \
  "Implement JWT verification in src/auth.py, add unit tests, and run pytest -q"
ligong merge <task_id>          # happy path: commit worktree, merge back, clean up
ligong clean <task_id> --force  # discard: force-remove worktree and temporary branch
```

> Prefer clicking to typing? `ligong setup vscode` packages and installs the status bar pill and sidebar console into any detected `code` / `cursor` / `windsurf` / `codium`, so switching profiles, watching streams, merging, and cleaning all happen in the editor.

---

<a id="console"></a>
## 🖥️ VS Code Console

A zero-terminal side panel that reads local state and `events.jsonl` directly: who is working, how much was offloaded, and which job failed.

<table>
  <tr>
    <td align="center" width="50%">
      <img src="assets/console-overview.png" width="340" alt="Ligong Console — overview" />
      <br/><sub><b>Overview</b>: 3-tier policy slider, active queue, pending worktrees, 7-day usage, recent jobs</sub>
    </td>
    <td align="center" width="50%">
      <img src="assets/console-stream.png" width="340" alt="Ligong Console — live event stream and model breakdown" />
      <br/><sub><b>Live event stream</b>: per-turn thinking, tool chips, final status, per-model breakdown</sub>
    </td>
  </tr>
</table>

- **Three-tier policy slider**: `主模型优先 | 均衡协作 | 力工优先` (`heavy | balanced | eco`) switches with one click and updates all installed Brain rules, skills, and hooks; the header shows the active model, reasoning effort, and global ON/OFF state.
- **Live event stream**: tails per-turn thinking and tool calls (e.g. `Read(...)`, `Edit(...)`, `Bash(...)`) from `events.jsonl`, with per-task selection, filters, and graceful stop that preserves written diffs.
- **Inline failure diagnostics**: failed or timed-out jobs show an error snippet right in the list; open the full output to inspect `errors[]`, `raw_stdout_tail`, `stderr`, and the resume hint instead of guessing where the Worker got stuck.
- **Deduplicated pending worktrees**: jobs sharing one worktree collapse into a single card labeled `· N 单共用` (`N jobs shared`); pending cards stay hidden while that worktree still has an active task.
- **Zero-terminal direct ops**: merge, clean, stop, switch models, and open task traces directly from the hover card or console.

---

<a id="profiles"></a>
## 🎚️ Delegation Profiles & Expected Savings

| Profile | Switch / Command | Brain (Architect) owns | Ligong (Worker) owns | Reference coding savings |
| :--- | :--- | :--- | :--- | :---: |
| **Paused (`off`)** | `ligong off` | 100% Brain-direct; auto-delegation and runtime hooks off | No automatic delegation (explicit `ligong` commands still work) | — |
| **Heavy (`主模型优先`)** | `ligong mode heavy` | Routine coding, refactors, docs, design trade-offs, diff review, interactive and host-only operations | High-noise isolation (large logs/datasets, wide audits with `--read-only`) and independent parallel workstreams (`batch`) | **~30–45%** |
| **Balanced (`均衡协作` · default)** | `ligong mode balanced` | Requirement clarification, architecture/design decisions, design docs/RFCs, localized fixes with quick tests, `git diff` acceptance, interactive and host-only operations | Wide codebase/PR audits, deep reviews, large log/data analysis (`--read-only`); substantial post-design implementation, broad refactoring, and heavy test/CI loops (`run` / `batch`) | **~50–65%** |
| **Eco (`力工优先`)** | `ligong mode eco` | ONLY requirement clarification, design decisions, concise specs, synthesizing final output from already-gathered results, diff/summary acceptance, tiny inline edits, interactive and host-only operations | Exploration, reviews, heavy local data/log processing, coding, test/CI loops, and long-form drafting from raw sources (`run` / `batch`; `--no-worktree` for non-git dirs), returning concise structured summaries | **~65–80%** |

> [!NOTE]
> **How to read the ranges**: These are reference ranges for typical coding tasks (multi-file edits, audits, log/data analysis, heavy test loops), not a billing guarantee. Actual savings scale with task size and how lean you keep Brain context: bigger tasks with more intermediate reads, writes, and test loops benefit more; dumping raw source/logs into the Brain before delegating or letting context balloon eats the gain. Keep specs tight, pin exact coordinates, review structured summaries and `git_diff`, and `/compact` at milestones. Tiny edits, quick questions, and architecture trade-offs are usually faster done directly on the Brain.

---

## 💡 Why Ligong?

Brains are expensive; workers are durable. Letting the smart model “just do the dirty work too” is neither cheap nor stress-free:

| Pain point | Typical approach / raw MCP | ⚡ Ligong |
| :--- | :--- | :--- |
| **Burning Brain quota** | Timers poll every 1–2 minutes, re-sending the full context just to ask “done yet?” | **Zero polling**: CLI runs locally; when the host supports background completion, the Brain waits and reviews once at the end |
| **MCP 3-minute timeout** | Synchronous calls die at 180s with `context deadline exceeded` | CLI has no 180s cap; MCP uses `asyncio.shield` against cancellation, caps `wait_seconds` at 150s, and cleanly returns `status='running'` + `next_action` |
| **Slow serial mega-tasks** | One 20+ file task grinds into a timeout and returns an empty error | **`ligong batch` parallelizes in one command**: unlimited concurrency by default (`--concurrency N` optional), one single wake-up when everything finishes |
| **Spinning / runaway workers** | The Worker stops editing or loops forever, then only reports “timeout” | **Activity watchdog + anti-spin + turn caps**: `--idle-timeout 300`, `--max-runtime 3600`, `--no-edit-turns 160`, `--max-turns 240`, plus a concrete `resume_hint` on stop |
| **Black-box debugging** | `-o json` only flushes at exit; failures show `exit 1` | **Live `stream-json` + full diagnostics**: `progress.md` / `events.jsonl` on disk, parsed qodercli JSON `errors[]`, plus `raw_stdout_tail`, `stderr`, and `partial_text` |
| **Polluted workspace** | The Worker edits your current branch directly; rollback is painful | **Isolated Git worktree** + `review` / `merge` / `clean`; merge conflicts automatically `git merge --abort` |
| **Slow cold starts** | `qodercli` auto-loads external Office/Context MCP plugins | **`--strict-mcp-config`** by default for fast starts; pass `--allow-external-mcp` only when you truly need them |

---

<a id="architecture"></a>
## 🧭 Architecture & Workflow

```mermaid
flowchart LR
    U["👤 Developer request"] --> B["🧠 Primary Brain<br/>Architect · plan & review"]
    B -->|"clarify / tiny edits / diff review"| B
    B -->|"spec, exact coordinates & verification"| C{"⚡ ligong CLI"}

    C -->|"one bounded task"| R["ligong run<br/>isolated worktree / --read-only"]
    C -->|"naturally splittable work"| BA["ligong batch<br/>unlimited concurrency by default · --concurrency N optional"]

    R --> W1["⚙️ Worker backend<br/>qodercli / codex · stream-json"]
    BA --> W2["⚙️ Worker A<br/>worktree / read-only sandbox"]
    BA --> W3["⚙️ Worker B<br/>worktree / read-only sandbox"]
    BA --> W4["⚙️ Worker N ..."]

    W1 --> AGG["📦 Structured JSON + git_diff<br/>progress.md · events.jsonl · diagnostics"]
    W2 --> AGG
    W3 --> AGG
    W4 --> AGG

    AGG -->|"all done · one wake-up"| REV["🔍 Brain reviews diff & tests"]
    REV -->|"approved"| M["🔀 ligong merge"]
    REV -->|"local rework"| RES["🔄 ligong run -r session_id"]
    REV -->|"discard"| CL["🧹 ligong clean --force"]
```

> For extra-long jobs, `ligong start` detaches from the shell, and `ligong wait <task_id>` or `ligong status <task_id>` picks it back up. `ligong watch` streams thinking and tool activity live in the terminal.

---

<a id="guardrails"></a>
## 🛡️ Key Guardrails (v0.2.0+)

- **Activity watchdog**: defaults to `--idle-timeout 300` (only declares a stall after 5 minutes with no recognizable progress event; `0` disables) and `--max-runtime 3600` (overall wall-clock ceiling; `0` unlimited). Long tasks that keep producing events are not killed by a short timer; termination escalates `SIGINT → SIGTERM → SIGKILL`.
- **Anti-spin and turn caps**: `--no-edit-turns 160` applies to write tasks — when consecutive turns have `write_tool_calls == 0` at the threshold, Ligong runs one git dirty-check; if the workspace really changed it records the edit as verified and continues, otherwise it stops with `timeout_reason=no_edit_spin` and a `resume_hint`. `--read-only` skips this check automatically; `0` disables it. `--max-turns 240` is a hard per-task turn ceiling (`0` disables).
- **Avoid Serial Chaining**: bundle investigation and deliverable generation into one worker pass (or parallel `ligong batch` shards). Once the required facts or metrics are already in the Brain, write the final synthesis directly instead of cold-starting a second worker for the same job.
- **Full error diagnostics**: parses qodercli JSON `errors[]` (array or string), `error`, `message`, and `error_code`, while retaining `raw_stdout_tail` and `stderr`. Failed, timed-out, or cancelled results include `partial_text`, `tool_trace_tail`, `timeout_reason`, `termination_method`, `session_resumable`, and a ready-to-run `resume_hint`. Terminal output is compact JSON by default (empty/null fields omitted); on-disk `result.json` is always complete, and `--full-json` prints the full payload.
- **Read-only `bwrap` sandbox**: `--read-only` uses Bubblewrap to expose the host filesystem read-only (`--ro-bind / /`), with a private `HOME` (`/dev/shm/ligong-home`) and private `/tmp`, plus selective read-only binds for Worker login config; the host project stays untouched. To persist a report, pass a dedicated empty directory outside the project via `--output-dir`; Ligong binds it writable and exposes it as `LIGONG_OUTPUT_DIR`. Note: this mode does not restrict network access and does not hide other readable host files; temporary sandbox sessions vanish on exit, so `-r` resume is unavailable.
- **Git worktree isolation and safe landing**: write tasks create branch `qoder/<slug>` and an isolated worktree (root `QODER_MCP_WORKTREE_ROOT`, default `~/.cache/qoder-mcp/worktrees`), with one writer per worktree. After manual edits or an interruption, run `ligong review <task_id>` to refresh the diff snapshot locally. `ligong merge <task_id>` requires a clean target repo on its original branch, auto-commits and merges, and runs `git merge --abort` on conflicts. Discard with `ligong clean <task_id> --force`. Use `--no-worktree` for non-git directories or resuming an existing worktree; pre-existing edits in the original directory are reported via `preexisting_files_excluded`.

---

<a id="cli"></a>
## 🛠️ CLI Guide

### 1. Single task (`ligong run`)

```bash
# ✍️ Code mode: isolated worktree by default, qoder backend (Auto · auto)
ligong run --cwd /path/to/repo --worktree-name feat-auth \
  "Implement JWT verification in src/auth.py, add unit tests, and run pytest -q"

# 🧠 Use Codex as the Worker: same worktree / watchdog / progress / read-only sandbox / merge
ligong run --backend codex --cwd /path/to/repo --read-only \
  "Deeply review the current changes for concurrency and boundary issues"

# 📖 Read-only review: zero writes to the host project (Linux + bwrap)
ligong run --cwd /path/to/repo --read-only \
  "Review git diff main..HEAD and output a severity-ranked findings list"

# 📄 Long spec from a file
ligong run --cwd /path/to/repo --worktree-name refactor-db -f /tmp/spec.md

# 🔄 Resume the original session (keeps prior context)
ligong run --cwd <worktree_path> --no-worktree -r <session_id> \
  "Fix the boundary conditions from review and rerun the unit tests"

# 📊 Read-only analysis with a persistent report outside the project
report_dir="$(mktemp -d)"
ligong run --cwd /path/to/repo --read-only --output-dir "$report_dir" \
  'Analyze the logs and write report.md under $LIGONG_OUTPUT_DIR'
```

> [!IMPORTANT]
> Write tasks require a Git repository and create an isolated worktree by default; detection failure aborts cleanly. `--no-worktree` writes directly into the original directory for non-git outputs or working-tree resumes.
>
> A default efficiency prompt tells the Worker to batch reads, script bulk checks in one call, keep output concise, and avoid nested subagents or ad-hoc cross-container builds. The executor requires a clean exit with a valid final `stream-json` `result`; startup banners or plain text are marked as failures.

### 2. Detached jobs (`ligong start` / `status` / `wait` / `watch` / `jobs` / `stop` / `prune`)

When the outer client shell might time out, start a detached job:

```bash
# 🚀 Start detached; returns task_id and progress_file
ligong start --cwd /path/to/repo --worktree-name big-refactor -f /tmp/spec.md

# 👀 Inspect live turns, idle seconds, and progress tail without blocking
ligong status <task_id>

# ⏳ Block until done and print JSON (live one-line progress on stderr; --wait-seconds slices without killing the job)
ligong wait <task_id>

# 📺 Follow live thinking/tool streams for all running jobs (including batch); replays the latest when idle
ligong watch
ligong watch <task_id>

# 📋 Recent jobs / 🛑 graceful stop / 🧹 old record cleanup
ligong jobs --limit 20
ligong stop <task_id>
ligong stop <task_id> --force     # start-detached jobs only; force after a 5s grace period
ligong prune --days 30            # preview by default; add --apply to delete
```

> [!NOTE]
> `stop` writes a per-job stop request; `stopping` means the request was accepted, and `wait` confirms the final state. On Linux, `--force` is only valid for detached `start` jobs; Ligong verifies process token, user, session, and job directory before stopping via pidfd, and refuses shared processes, legacy records, or mismatched identities. `prune` is a dry-run by default and only removes recognized files from finished jobs with no existing worktree, skipping active jobs, unknown files, failed tasks, and the stats ledger.
>
> **No more black box**: during `run` / `batch` / `wait`, each turn’s thinking summary and tool call is streamed as a compact one-liner to `stderr` (never polluting the structured JSON on `stdout`; silence with `-q` or `LIGONG_QUIET=1`), while full thinking and traces land in `progress.md` and `events.jsonl`.

### 3. Parallel batch (`ligong batch`)

Prepare `/tmp/tasks.json`:

```json
[
  {
    "name": "part-core",
    "read_only": true,
    "prompt": "Review the 5 core files in the core module and analyze edge cases..."
  },
  {
    "name": "part-cli",
    "read_only": true,
    "prompt": "Review cli/backend integration and documentation consistency..."
  },
  {
    "name": "tests",
    "use_worktree": true,
    "prompt": "Run the full pytest suite and report failures and timing..."
  }
]
```

Run them concurrently with one command:

```bash
# Unlimited concurrency by default (--concurrency 0); pass --concurrency N to throttle
ligong batch --cwd /path/to/repo --tasks-file /tmp/tasks.json
```

Batch items can override `name`, `prompt`, `cwd`, `backend`, `use_worktree`, `worktree_name`, `read_only`, `output_dir`, `model`, `reasoning_effort`, `idle_timeout`, `timeout`, and more — so one batch can mix `qoder` / `codex`, read-only audits, and write tasks.

### 4. Review, merge, clean (`ligong review` / `merge` / `clean`)

- **Exclusive writes and snapshots**: one writer per managed worktree at a time. After manual edits or after taking over an interrupted/timed-out job, run `ligong review <task_id>` (pure local diff and merge snapshot refresh, no model call).
- **Merge and cleanup**: the target repository must be clean and still on its original branch; conflicts automatically run `git merge --abort`.

```bash
ligong review <task_id>             # 🔍 refresh diff and merge snapshot
ligong merge <task_id>              # ✅ commit worktree → merge into main branch → clean up
ligong merge <task_id> --no-cleanup # merge but keep worktree and branch
ligong clean <task_id> --force      # 🗑️ discard changes and force-clean
```

> [!TIP]
> Terminal `stdout` for `run` / `batch` / `wait` is compact JSON by default; on-disk `result.json` keeps every field, and `--full-json` prints the full payload. Completed tasks report a deterministic saving hint in `usage.offload_hint` (and batch top-level `offload_hint`): inside an Antigravity session it reads the current Brain turn cost from `transcript.jsonl` and shows `本轮省 ~XXk tok (~XX%)`; batch subtasks show `子任务分担 ~XXk tok`; standalone terminal runs show `单任务省 ~XXk tok (~XX%)`. `ligong doctor` checks `qodercli`, `codex`, `git`, and `bwrap` read-only readiness.

### 5. Token and workload telemetry (`ligong stats`)

Every task appends estimated token and workload metrics to the local ledger `~/.cache/ligong/stats.jsonl` (override with `LIGONG_STATS_FILE`), and can compare against Antigravity / Codex Brain transcripts:

```bash
ligong stats                    # dashboard for task and Brain transcript tokens/workload
ligong stats --days 7           # last 7 days only
ligong stats --json             # JSON output for scripting
ligong stats --brain codex      # a single Brain (all / antigravity / codex)
ligong stats --no-brain         # skip Brain transcript comparison (alias for --brain none)
ligong stats --stats-file /path/to/stats.jsonl
```

> [!NOTE]
> Worker-reported values may be zero. Character estimates, context usage, and Codex session cumulative counts use different definitions, so subtracting them is not real savings. Prefer event timestamps and in-window deltas for per-day queries; legacy records without timestamps fall back to file mtime.

---

<a id="mcp"></a>
## 🔌 MCP Server Mode

For MCP-only clients such as **Claude Desktop / Cursor / Zed**, use the bundled `ligong-mcp` stdio server:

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
<summary>📋 View all 11 MCP tools</summary>

| Tool | Purpose |
| :--- | :--- |
| `list_qoder_models` | List models and defaults available to the current `qodercli` account |
| `dispatch_to_qoder` | Dispatch a task; built-in safe wait (default 120s, capped at 150s) avoids MCP timeouts, keeps running in background instead of killing on timeout |
| `run_qoder_batch` | Run multiple tasks in parallel with one call (`concurrency=0` unlimited by default; after the safe wait, returns `status='running'` + `next_action` if unfinished) |
| `wait_qoder_task` | Keep waiting for a background task and return the complete result plus `git_diff` |
| `start_qoder_task` | Start a task immediately in the background for parallel fan-out |
| `get_qoder_task` | Query live progress (`turns_completed`, `last_activity`) or final results |
| `list_qoder_tasks` | List all tasks in the current MCP session |
| `cancel_qoder_task` | Cancel a running background task |
| `review_qoder_worktree` | Regenerate the full diff and merge snapshot by task ID without calling a model |
| `merge_qoder_worktree` | Auto-commit, merge into the main branch, and clean up the worktree (conflicts auto-abort) |
| `cleanup_qoder_worktree` | Remove a worktree (optionally delete the temporary branch) |

</details>

---

<a id="multi-brain"></a>
## 🧠 Multi-Brain Setup & Global Commands

`ligong setup <brain>` is idempotent and only replaces the `<!-- QODER_WORKER_START/END -->` marker block (or `# LIGONG_MCP_START/END` for Codex MCP config), leaving your other custom rules untouched. Use `--dry-run` to preview.

| Brain | Install command | What gets written | Telemetry |
| :--- | :--- | :--- | :--- |
| **Antigravity** | `ligong setup antigravity`<br/>`ligong setup antigravity --no-hooks` | `~/.gemini/GEMINI.md` (Phase 0 role policy) + `~/.gemini/config/skills/qoder-worker/SKILL.md` + `~/.gemini/config/plugins/ligong-orchestrator/` (`plugin.json` and `hooks.json` runtime hooks) | `ligong stats --brain antigravity` |
| **Codex CLI / VS Code Codex** | `ligong setup codex`<br/>`ligong setup codex --with-mcp` | `~/.codex/AGENTS.md` + `~/.codex/skills/qoder-worker/SKILL.md`; `--with-mcp` also writes the `[mcp_servers.ligong]` block into `~/.codex/config.toml` | `ligong stats --brain codex` |
| **Claude Code** | `ligong setup claude` | `~/.claude/CLAUDE.md` | — |
| **VS Code / Cursor / Windsurf / VSCodium** | `ligong setup vscode` | Packages the `vscode-ligong` VSIX and installs it into detected editors; status bar pill plus sidebar console | Hover card / console |

Antigravity runtime hooks installed under `~/.gemini/config/plugins/ligong-orchestrator/hooks.json`:

- **`PreToolUse` (`ligong-subagent-guard`)**: blocks built-in `invoke_subagent` (`research` / `self`) calls for code/data work and redirects them to `ligong`; non-coding subagents such as `browser` / `image-generator` stay allowed. It also prefixes execute commands starting with `ligong` for clean summaries and skips remote/external commands. Scope exclusions are supported via the `<!-- LIGONG_SCOPE_START/END -->` block in GEMINI.md and `LIGONG_EXCLUDE_PATHS`.
- **`PreInvocation` (`ligong-agent-usage-reminder`)**: profile-aware nudges — `heavy` only speaks up on long exploration (≥10 steps) or long sessions (≥60 steps); `balanced` nudges after ≥3 solo file edits or ≥5 exploration steps; `eco` nags earlier (≥2 files / ≥4 steps). Reminders are debounced (12 steps) and include a post-Ligong badge drift check (8 steps) plus a large-context (≥180k tokens) `/compact` tip.

### Global switches, profiles, and handy commands

```bash
ligong mode eco          # 🔋 Worker-first: Brain keeps only decisions, specs, and acceptance
ligong mode balanced     # ⚖️ Balanced (default): plan and tiny fixes on Brain; heavy work and audits on Ligong
ligong mode heavy        # ⚡ Brain-first: routine work on Brain; isolate high-noise and parallel work
ligong off / ligong on   # ⏸️ pause / resume auto-delegation (keeps the selected profile)
ligong mode              # 🔍 show current ON/OFF, profile, and default model
ligong model Auto -e auto  # ⚙️ switch default worker model and effort (persisted in state.json)
ligong model --reset     # 🔄 restore built-in defaults (qoder · Auto · auto)
```

| Command | What it does |
| :--- | :--- |
| `ligong mode [heavy\|balanced\|eco]` | Switch delegation profile and sync installed Brain rules, skills, and hooks (prints `status` when omitted) |
| `ligong on` / `ligong off` | Globally enable / pause auto-delegation and runtime hooks |
| `ligong model [model] [-e effort] [-b qoder\|codex] [--reset]` | Inspect or persist default Worker backend, model, and reasoning effort; supports `--dry-run` |
| `ligong watch [task_id]` | Follow live thinking and tool streams in the terminal (including batch shards) |
| `ligong doctor` | Health-check `qodercli`, `codex`, `git`, `bwrap`, and default watchdog settings |
| `ligong stats [--days N] [--json] [--brain ...]` | Token and workload telemetry across tasks and Brain transcripts |
| `ligong prune --days N [--apply]` | Preview by default, then remove expired completed local job records with `--apply` |

<details>
<summary>📝 Preview the Phase 0 rules written by <code>ligong setup antigravity</code> (current <code>balanced</code> / <code>eco</code> role boundaries)</summary>

`balanced` (default, Architect/Editor Mode) role boundaries:

```markdown
- Phase 0 Intent Gate (`balanced` — Decision, Localized Fixes & Docs on Brain; Audits & Substantial Implementation on Worker):
  1. Architect, Docs & Localized Fixes (Brain): requirement clarification, architecture/design decisions, design docs/RFCs, localized bug fixes with quick tests, `git diff` acceptance review, and interactive or host-only external operations.
  2. Exploration & Isolation (MUST delegate via `ligong run --read-only` / `ligong batch --read-only`): wide codebase/PR audits, deep reviews, and large log/data analysis (`--output-dir <empty_dir>` for persistent reports).
  3. Substantial Post-Design Execution (MUST delegate via `ligong run` / `ligong batch`): once spec & acceptance checks are clear, delegate substantial multi-component implementation, broad refactoring, and heavy test/CI fix loops (`--no-worktree` for non-git dirs) — even if Brain already inspected files while planning.
  4. No Built-in Subagents: NEVER spawn `invoke_subagent` (`research` / `self`) for code/data work — always route to `ligong` (non-coding `browser` / `image-generator` subagents stay allowed).
```

`eco` (Worker-first, Minimal-Brain Orchestrator) role boundaries:

```markdown
- Phase 0 Intent Gate (`eco` — Pure Orchestrator — Offload Heavy Read/Write Work to Preserve Brain Context):
  1. Pure Orchestrator (Brain ONLY): requirement clarification, design decisions, concise spec writing, synthesizing/writing final output from already-gathered results, `git diff` / summary acceptance review, tiny inline edits, and interactive or host-only external operations.
  2. Offload Read/Write Work (MUST delegate via `ligong run` / `ligong batch`): delegate exploration, reviews, heavy local data/log processing (`--read-only`), coding, test/CI loops, and heavy long-form document/report drafting from raw sources (`--no-worktree` for non-git dirs); request concise structured summaries and avoid pulling bulky raw files into Brain context.
```

Shared Speed & Sharding rules (excerpt):

- **Mandatory `ligong batch` Sharding**: when work naturally splits into independent repos, modules, or review/analysis angles, never stuff everything into one serial `ligong run`; split naturally and submit one `ligong batch --cwd <dir> --tasks-file <file>` (unlimited concurrency by default; pass `--concurrency N` only to throttle).
- **Pin Exact Coordinates**: pack exact file paths and symbol/line anchors, explicit directory/file scope boundaries, and one exact verification command into every spec; for bulk audits, ask the Worker to gather facts in a single script.
- **Respect User Model Settings**: never pass `-m` / `--model` / `--reasoning-effort` or `--backend codex` unless the user explicitly requested it.
- **Avoid Serial Chaining**: bundle investigation and deliverable generation into one worker pass (or parallel `ligong batch` shards); once required facts/metrics are already in the Brain, write the final synthesis directly instead of cold-starting a second worker.
- **Stall Escalation**: if a Worker stalls (`turns_completed == 0`), drifts off-spec, or still fails after one `resume_hint` retry, stop retrying and take over on the Brain immediately.
- **Review & Landing**: use `--read-only` for reviews, with `--output-dir` for persistent reports; after manual edits or interruption, run `ligong review <task_id>` to refresh the diff first; land with `ligong merge <task_id>` or discard with `ligong clean <task_id> --force`.

</details>

---

<a id="env"></a>
## ⚙️ Environment Variables

Resolution order for model / backend: explicit CLI flag > environment variable > persisted preference in `~/.config/ligong/state.json` > built-in default.

| Variable | Default | Description |
| :--- | :--- | :--- |
| `QODER_DEFAULT_MODEL` | `Auto` | Default Qoder model (overridden by explicit `-m` or `ligong model`) |
| `QODER_DEFAULT_REASONING_EFFORT` | `auto` | Default reasoning effort (`auto` uses the model’s adaptive budget; accepts `none` / `low` / `medium` / `high` / `xhigh` / `max`) |
| `QODERCLI_BIN` | Auto-detect `PATH` / `~/.local/bin/qodercli` | Custom `qodercli` executable path |
| `LIGONG_DEFAULT_BACKEND` | `qoder` | Default Worker backend (`qoder` / `codex`; override via `-b` or `ligong model -b`) |
| `CODEX_BIN` | Auto-detect `PATH` / `~/.local/bin/codex` | Custom `codex` CLI path (used with `--backend codex`) |
| `CODEX_HOME` | `~/.codex` | Codex config directory (selectively bound in read-only sandbox; used by the extension for sessions) |
| `LIGONG_CODEX_MODEL` | Unset (Codex default) | Default model override for `--backend codex` |
| `LIGONG_CODEX_REASONING_EFFORT` | Unset (Codex default) | Default reasoning effort override for `--backend codex` |
| `LIGONG_ALLOW_NESTED` | `0` | Recursion guard blocks nested workers by default (child gets `LIGONG_WORKER=1` and `Agent,Skill` tools are disallowed); set `1` to allow nesting |
| `QODER_MCP_WORKTREE_ROOT` | `~/.cache/qoder-mcp/worktrees` | Root directory for isolated worktrees |
| `LIGONG_IDLE_TIMEOUT` | `300` | Activity watchdog seconds (stalls only after no progress events; `0` disables) |
| `LIGONG_MAX_RUNTIME` | `3600` | Overall per-task wall-clock ceiling in seconds (`0` unlimited) |
| `LIGONG_MAX_TURNS` | `240` | Max turns per task (`--max-turns` overrides; `0` disables) |
| `LIGONG_NO_EDIT_TURNS` | `160` | Zero-edit anti-spin threshold for write tasks (`--no-edit-turns` overrides; `0` disables; skipped for `--read-only`) |
| `LIGONG_RUNS_DIR` | `~/.cache/ligong/runs` | Storage for `progress.md` / `events.jsonl` / `meta.json` / `result.json` |
| `LIGONG_STATE_FILE` | `$XDG_CONFIG_HOME/ligong/state.json` | Global switch, profile, and default-model state file (`~/.config/ligong/state.json` when XDG is unset) |
| `LIGONG_STATS_FILE` | `~/.cache/ligong/stats.jsonl` | Token and workload telemetry ledger path |
| `LIGONG_MODELS_CACHE_FILE` | `~/.cache/ligong/models_cache.json` | Local model catalog cache for the VS Code console |
| `LIGONG_TRACE` | `1` | Set to `0` to omit prompts, tool arguments, and intermediate text from progress/events (final results, diffs, stderr, and errors may still contain sensitive data) |
| `LIGONG_QUIET` | `0` | Set to `1` to globally silence live `stderr` progress heartbeats (same as `-q`) |
| `LIGONG_DISABLE_BRAIN_CONTEXT` | `0` | Set to `1` to skip Antigravity current-turn transcript reads; `offload_hint` falls back to single-task estimates |
| `LIGONG_DISABLE_HOOKS` | `0` | Set to `1` to temporarily silence all runtime lifecycle hooks (or uninstall via `ligong setup antigravity --no-hooks`) |
| `LIGONG_EXCLUDE_PATHS` | Unset | Colon/comma-separated paths or directory names whose workspaces skip runtime hook reminders |
| `LIGONG_OUTPUT_DIR` | Sandbox-only injection | Points the Worker at the host `--output-dir` for persistent reports under `--read-only --output-dir` |
| `LIGONG_WORKER` / `LIGONG_WORKER_BACKEND` / `LIGONG_NESTING_DEPTH` | Injected by Ligong | Worker child process recursion guards; do not set manually |

---

## 📂 Project Structure

```text
ligong-qoder-mcp/
├── .github/workflows/
│   ├── ci.yml               # CI: Python 3.10/3.13 tests, Ruff, VS Code extension tests, VSIX checks
│   └── release.yml          # Release: verify versions, build wheel/sdist/VSIX + SHA256SUMS
├── LICENSE                  # MIT
├── pyproject.toml           # Metadata and ligong / ligong-mcp / ligong-hook entry points
├── README.md                # Chinese documentation (default)
├── README.en.md             # English documentation
├── assets/
│   ├── logo.svg
│   ├── console-overview.png # VS Code console overview screenshot (2x)
│   └── console-stream.png   # Live event stream and model breakdown screenshot (2x)
├── vscode-ligong/           # Zero-dependency VS Code / Cursor / Windsurf status bar and sidebar console
│   ├── README.md
│   ├── package.json         # Extension manifest (v0.2.0) with commands/config contributions
│   ├── scripts/package_vsix.py
│   ├── media/               # Icons and sidebar art
│   ├── src/                 # extension.js / state.js / studioHtml.js
│   └── test/state.test.js   # Node built-in tests: snapshot, pending worktree dedupe, console markup
├── benchmarks/
│   ├── model_arena.py       # 4-pillar arena (repair / adversarial review / algo synthesis / stream protocol)
│   ├── real_eval.py         # 3-scenario end-to-end Worker evaluation script
│   ├── live_brain_tokens.py # Paired real-billing Brain token benchmark
│   └── ...
├── src/ligong/
│   ├── __init__.py
│   ├── backends/            # Pluggable Worker adapters (qoder / codex, unified command/events/read-only mounts)
│   ├── cli.py               # CLI: run/start/wait/status/watch/jobs/stop/prune/batch/review/merge/clean/models/model/doctor/setup/on/off/mode/stats
│   ├── config.py            # Model, timeout, permissions, state file, and bwrap read-only command construction
│   ├── engine.py            # Subprocess execution, activity watchdog, anti-spin/turn caps, graceful stop
│   ├── events.py            # stream-json parsing, errors[] / raw_stdout_tail / diagnostic extraction
│   ├── git_ops.py           # Worktree isolation, diff snapshots, safe merge, conflict rollback
│   ├── hooks.py             # Lifecycle hooks: subagent guard, profile-aware debounced reminders, badge drift, compact tip
│   ├── jobs.py              # Detached jobs, incremental progress/events, graceful stop, old record pruning
│   ├── processes.py         # Detached job identity verification and forced termination
│   ├── server.py            # Task scheduling and 11 MCP tools
│   ├── setup.py             # Idempotent multi-Brain installer (antigravity / codex / claude / vscode) and rule rendering
│   ├── stats.py             # Token estimates, ledger, savings accounting, Brain transcript comparison
│   └── tasks.py             # Task state, result shapes, recovery hints, and metadata
└── tests/                   # Offline unit tests and real temporary-git-repo integration tests
```

---

## 🧪 Local Tests & Model Arena

```bash
# Python unit and integration tests (watchdog, diagnostics, setup, stats, git worktree, ...)
uv run python -W error::SyntaxWarning -m unittest discover -s tests -v

# VS Code console and status snapshot tests
(cd vscode-ligong && npm test)

# Verify the 4-pillar graders offline (zero network)
uv run python benchmarks/model_arena.py --self-check

# Run the 4-pillar capability + speed arena for chosen or all Worker models (resumable, writes LEADERBOARD.md)
uv run python benchmarks/model_arena.py --models Auto Fast DeepSeek-Flash Qwen4-Max \
  --effort auto --concurrency 6 --output-dir /tmp/arena-out
```

> [!NOTE]
> Integration tests build real Git repositories inside temporary directories to verify worktree isolation, diff snapshots, auto-commit merges, and conflict `git merge --abort` without touching your repositories. `benchmarks/model_arena.py` defaults to `--concurrency 6`, `--timeout 210`, and `--effort auto`, and supports `--models all` and `--self-check`.

---

<div align="center">
<sub>MIT License · Let the smart Brain do only the smart things.</sub>
</div>
