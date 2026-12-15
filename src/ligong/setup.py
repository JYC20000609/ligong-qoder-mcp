from __future__ import annotations

import json
import os
import shutil
import stat
import tempfile
from pathlib import Path
from typing import Any

try:
    import tomllib
except ImportError:  # Python 3.10
    import tomli as tomllib

from .config import (
    DEFAULT_MODEL_FALLBACK,
    DEFAULT_REASONING_EFFORT_FALLBACK,
    _resolve_model,
    _resolve_qoder_bin,
    _resolve_reasoning_effort,
)

QODER_WORKER_START = "<!-- QODER_WORKER_START -->"
QODER_WORKER_END = "<!-- QODER_WORKER_END -->"

LIGONG_MCP_START = "# LIGONG_MCP_START"
LIGONG_MCP_END = "# LIGONG_MCP_END"

SUPPORTED_BRAINS = ("antigravity", "codex", "claude")

ANTIGRAVITY_GEMINI_RULE = """\
## Ligong (Qoder Worker) Auto-Delegation

- **Route by intelligence demand (default to `ligong` for low-intelligence work)**:
  - **Keep on Brain (high intelligence or instant trivial)**: architecture decisions, ambiguous trade-offs, complex cross-system root-cause reasoning, final diff/result verification, high-risk interactive ops, OR trivial 1–2 command instant lookups / tiny single-file edits (≤15 lines) where spawning a worker is slower than doing it inline.
  - **Auto-delegate to `ligong` CLI (`Qwen4-Max` + `max` reasoning)** whenever the work has **low-to-medium intelligence demand**:
    - **Information gathering & verification**: multi-repo/multi-branch version & diff comparisons, codebase/config/PR auditing, log/metric digging, evidence collection (use `ligong run --read-only` or `ligong batch --read-only`).
    - **Implementation & testing**: new features or well-scoped fixes once Brain sets the approach, multi-file refactoring, unit/integration tests, helper/verification scripts, batch edits (>15 lines or ≥2 files).
    - **Mechanical / non-code work**: report drafting/merging/formatting, doc updates, bulk file operations, repetitive scripts (use `--no-worktree` for non-git/data/report directories).
  - **Split debugging/testing by intelligence**: even during complex debugging or testing, delegate all low-intelligence legwork (log scanning, version/commit diffing, writing repro/check scripts, summarizing results) to `ligong`; Brain only synthesizes root cause and makes final calls.
- **Prefer `ligong` over built-in subagents**: whenever delegating or parallelizing execution work, ALWAYS use `ligong run` / `ligong batch` instead of spawning built-in subagents so heavy work burns Qoder quota instead of primary Brain quota.
- **Rules to keep Ligong fast & reliable**:
  1. **Pin exact paths in the spec**: always pass concrete target files + 1–2 reference/template files so Ligong stays focused instead of wandering. Never ask Ligong to run heavy multi-minute native/source builds—delegate code/recipe/test/analysis/report work + fast checks only.
  2. **NEVER pass a short `--timeout`**: Ligong uses an **activity-based idle watchdog** (`--idle-timeout 300`) with a 1-hour runtime ceiling (`--max-runtime 3600`), so active long tasks run to completion without being cut off.
  3. **Parallelize upfront**: for >6 files, multi-part analysis, or large PR reviews, split into 2–4 focused subtasks via ONE background `run_command` (`WaitMsBeforeAsync=500`):
     `ligong batch --cwd <dir> --tasks-file <file>`
  4. **Single focused task**: run in background via `run_command` (`WaitMsBeforeAsync=500`):
     `ligong run --cwd <dir> --worktree-name <slug> "<spec>"` (use `--read-only` for reviews, `--no-worktree` for explicit direct writes, and optional `--backend codex` when you want a cross-model review or harder debugging; for extra-long jobs that must survive shell disconnects, use `ligong start` + `ligong wait <task_id>`).
  5. **ZERO polling & ZERO timers**: NEVER use `schedule` timers or polling loops — let OS background-task completion wake you ONCE.
  6. **NEVER debug `ligong`/`qodercli`**: no `PONG` pings or log digging. On stall/timeout, read `progress_file` / `partial_text` and run `resume_hint` once to wrap up (it automatically avoids broken `-r` on mid-tool interrupts); if `turns_completed == 0`, handle directly.
  7. **Land cleanly**: review `git_diff` / output, then `ligong merge <task_id>` (or `ligong clean <task_id> --force`).
  8. **Attribution footer (1–2 lines max)**: ONLY when `ligong` was actually used, end your final reply with a horizontal divider (`---`) followed by a compact badge line using the task-type icon (`🛠️` 编码 / coding, `🔍` 审查 / review, `📊` 分析 / report, `⚡` 并发 / batch), the verbatim `offload_hint` from Ligong's JSON output (`usage.offload_hint` or batch top-level `offload_hint`; omit token segment if absent, never fabricate numbers), a concrete summary of what Ligong produced (naming key modules/files/artifacts and Brain review status, ~20–50 chars, not overly terse), and clickable link(s) to `progress_file`, e.g.:
     `---`
     `` **`⚡ LIGONG · 并发`** `Qwen4-Max · 3路 22轮/48s · 本轮省 ~38.1k tok (~62%)` — 编写单元测试、实现观察器脚本、核对台架日志证据并起草验证报告，大脑已逐项复核 · [trace](file://<progress_file>) ``
     Omit this footer completely when `ligong` was not used.
"""

ANTIGRAVITY_SKILL = """\
---
name: qoder-worker
description: Delegate coding, refactoring, testing, PR reviews, log/data analysis, report merging, and repetitive mechanical tasks to the local qodercli worker via the zero-polling `ligong` CLI instead of burning Brain quota.
---

# qoder-worker

Hand off heavy or mechanical tasks to the local `qodercli` worker (`Qwen4-Max` + `max` reasoning) without burning primary Brain quota.

## When to use (route by intelligence demand)
- Default to `ligong` for **any low-to-medium intelligence work**: multi-repo/branch version & diff comparisons, codebase/PR/config audits, log/metric digging (`--read-only`), well-scoped coding/refactoring/tests/scripts (>15 lines or ≥2 files), report drafting/merging, doc updates, and repetitive tasks (`--no-worktree` for non-git dirs).
- During complex debugging/testing, offload all mechanical evidence-gathering (log scanning, diff tables, verification scripts) to `ligong`; keep only high-intelligence reasoning and final decisions on Brain.
- Any task where you would otherwise spawn a built-in subagent — use `ligong` instead to save Brain quota!

## How to delegate
1. Single focused task — run in background via `run_command` with `WaitMsBeforeAsync=500`:
   `ligong run --cwd <dir> --worktree-name <slug> "<spec>"` (or `--read-only` for reviews, `--no-worktree` for direct writes; use `ligong start` + `ligong wait <task_id>` for extra-long detached jobs)
2. Multi-part / >6 files / large PR — write a tasks JSON, then run ONE `ligong batch --cwd <dir> --tasks-file <file>`.
3. Review the returned `git_diff` / output (or `progress_file` on interruption), then `ligong merge <task_id>` (or `ligong clean <task_id> --force`).

## Rules
- Handle directly ONLY for high-intelligence reasoning/decisions, pure Q&A, or trivial 1–2 command instant lookups / tiny single-file edits (≤15 lines).
- NEVER pass a short `--timeout` — Ligong uses an activity-based idle watchdog (`300s` idle, `3600s` ceiling) so active heavy tasks finish cleanly.
- NEVER use `schedule` timers or poll — wait for the OS process-exit wakeup.
- NEVER debug `ligong` / `qodercli`.
- ONLY when `ligong` was used, end your reply with `---` + 1 compact badge line (`` **`🛠️ LIGONG · 编码`** `` / `🔍 审查` / `📊 分析` / `⚡ 并发` + model/turns/time + verbatim `offload_hint` from JSON if present + concrete list of modules/files/artifacts handled & Brain review status + `[trace](file://<progress_file>)`); omit completely when unused.
"""

CODEX_AGENTS_RULE = """\
## Ligong (Qoder Worker) Auto-Delegation

- **Route by intelligence demand (default to `ligong` for low-intelligence work)**:
  - **Keep on Brain (high intelligence or instant trivial)**: architecture decisions, ambiguous trade-offs, complex cross-system root-cause reasoning, final diff/result verification, high-risk interactive ops, OR trivial 1–2 command instant lookups / tiny single-file edits (≤15 lines) where spawning a worker is slower than doing it inline.
  - **Auto-delegate to `ligong` CLI (`Qwen4-Max` + `max` reasoning)** whenever the work has **low-to-medium intelligence demand**:
    - **Information gathering & verification**: multi-repo/multi-branch version & diff comparisons, codebase/config/PR auditing, log/metric digging, evidence collection (use `ligong run --read-only` or `ligong batch --read-only`).
    - **Implementation & testing**: new features or well-scoped fixes once Brain sets the approach, multi-file refactoring, unit/integration tests, helper/verification scripts, batch edits (>15 lines or ≥2 files).
    - **Mechanical / non-code work**: report drafting/merging/formatting, doc updates, bulk file cleanup/migration, repetitive scripts (pass `--no-worktree` for non-git/data/report directories).
  - **Split debugging/testing by intelligence**: even during complex debugging or testing, delegate all low-intelligence legwork (log scanning, version/commit diffing, writing repro/check scripts, summarizing results) to `ligong`; Brain only synthesizes root cause and makes final calls.
- **Prefer `ligong` over Codex built-in subagents**: whenever you want to delegate or parallelize heavy/mechanical work, **use `ligong run` / `ligong batch` INSTEAD of spawning Codex subagents**, so execution uses Qoder quota rather than burning Codex quota. Always use the default `qoder` backend from Codex—do NOT pass `--backend codex` unless the user explicitly asks (avoids burning the same quota and nesting).
- **Keep Ligong fast & never cut off active work**:
  - Always include **exact target files + 1–2 reference/template files** in the spec so Ligong stays focused instead of wandering.
  - **NEVER pass a short `--timeout`** (e.g. 180s / 600s)! Ligong uses an **activity-based idle watchdog** (`--idle-timeout 300`) with a 1-hour ceiling (`--max-runtime 3600`), so active heavy tasks run to completion without premature kill.
  - For heavy/long tasks where the client shell might disconnect, prefer **detached persistent jobs**: `ligong start --cwd <dir> ... "<spec>"` followed by `ligong wait <task_id>` (never kills the job if your shell wait window ends).
  - Keep Ligong focused on **code/recipe/test/analysis/report work + fast checks**; do NOT delegate heavy multi-minute native/source builds or large downloads to Ligong.
- **Parallelize** >6 files, multi-part reports/analysis, or large PRs upfront via ONE `ligong batch --cwd <dir> --tasks-file <file>` call.
- **Single focused task**: `ligong run --cwd <dir> --worktree-name <slug> "<spec>"` (use `--read-only` for reviews and `--no-worktree` for explicit direct writes).
- **MCP fallback**: if the shell sandbox blocks network/worktree access and `ligong` MCP tools are available, fall back to `dispatch_to_qoder` / `run_qoder_batch` / `wait_qoder_task` / `merge_qoder_worktree`.
- **Never waste turns debugging** `ligong` / `qodercli` (`PONG` probes or logs); on stall/timeout inspect `progress_file` / `partial_text` and run `resume_hint` once (it automatically avoids broken `-r` on mid-tool interrupts), or handle directly if `turns_completed == 0`.
- **Attribution footer (1–2 lines max)**: ONLY when `ligong` was actually used, end your final reply with a horizontal divider (`---`) followed by a compact badge line using the task-type icon (`🛠️` 编码 / coding, `🔍` 审查 / review, `📊` 分析 / report, `⚡` 并发 / batch), the verbatim `offload_hint` from Ligong's JSON output (`usage.offload_hint` or batch top-level `offload_hint`; omit token segment if absent, never fabricate numbers), a concrete summary of what Ligong produced (naming key modules/files/artifacts and Brain review status, ~20–50 chars, not overly terse), and clickable link(s) to `progress_file`, e.g.:
  `---`
  `` **`⚡ LIGONG · 并发`** `Qwen4-Max · 3路 22轮/48s · 本轮省 ~38.1k tok (~62%)` — 编写单元测试、实现观察器脚本、核对台架日志证据并起草验证报告，大脑已逐项复核 · [trace](file://<progress_file>) ``
  Omit this footer completely when `ligong` was not used.
"""

CODEX_SKILL = """\
---
name: qoder-worker
description: Delegate coding, refactoring, testing, PR reviews, log/data analysis, report merging, and repetitive mechanical tasks to the local qodercli worker via `ligong` CLI instead of spawning Codex subagents.
---

# qoder-worker

Hand off heavy or mechanical tasks to the local `qodercli` worker (`Qwen4-Max` + `max` reasoning) instead of burning Codex quota with built-in subagents.

## When to use (route by intelligence demand)
- Default to `ligong` for **any low-to-medium intelligence work**: multi-repo/branch version & diff comparisons, codebase/PR/config audits, log/metric digging (`--read-only`), well-scoped coding/refactoring/tests/scripts (>15 lines or ≥2 files), report drafting/merging, doc updates, and repetitive tasks (`--no-worktree` for non-git dirs).
- During complex debugging/testing, offload all mechanical evidence-gathering (log scanning, diff tables, verification scripts) to `ligong`; keep only high-intelligence reasoning and final decisions on Brain.
- Any parallelizable subtask where you would otherwise spawn Codex subagents — prefer `ligong batch`!

## How to delegate
1. Single focused task:
   `ligong run --cwd <dir> --worktree-name <slug> "<spec>"` (use `--read-only` for reviews, `--no-worktree` for direct writes)
2. Long/heavy task that must survive shell timeouts — use detached persistent mode:
   `ligong start --cwd <dir> ... "<spec>"` then `ligong wait <task_id>` (or `ligong status <task_id>`)
3. Multi-part / >6 files / large PR — write a tasks JSON, then run ONE:
   `ligong batch --cwd <dir> --tasks-file <file>`
4. Review the returned `git_diff` / output (or `progress_file`), then `ligong merge <task_id>` (or `ligong clean <task_id> --force`).

## MCP fallback
If the shell sandbox blocks network/worktree access and `ligong` MCP tools are available, use `dispatch_to_qoder` / `run_qoder_batch` / `wait_qoder_task` / `merge_qoder_worktree`.

## Rules
- Handle directly ONLY for high-intelligence reasoning/decisions, pure Q&A, or trivial 1–2 command instant lookups / tiny single-file edits (≤15 lines).
- NEVER pass a short `--timeout` — Ligong uses an activity-based idle watchdog (`300s` idle, `3600s` ceiling) so active heavy tasks are not killed mid-work.
- NEVER debug `ligong` / `qodercli` (`PONG` probes or logs); on stall/timeout inspect `progress_file` and run `resume_hint` once, or handle directly if `turns_completed == 0`.
- ONLY when `ligong` was used, end your reply with `---` + 1 compact badge line (`` **`🛠️ LIGONG · 编码`** `` / `🔍 审查` / `📊 分析` / `⚡ 并发` + model/turns/time + verbatim `offload_hint` from JSON if present + concrete list of modules/files/artifacts handled & Brain review status + `[trace](file://<progress_file>)`); omit completely when unused.
"""

CLAUDE_RULE = """\
## Ligong (Qoder Worker) Delegation

- **Route by intelligence demand**: keep high-intelligence architecture/root-cause reasoning, final sign-off, pure Q&A, and trivial 1–2 command lookups / tiny single-file edits (≤15 lines) on Brain; **default to `ligong` CLI (`Qwen4-Max` + `max` reasoning)** for all low-to-medium intelligence work — multi-repo/branch version & diff checks, codebase/PR/config audits, log/metric digging (`--read-only`), well-scoped coding/refactoring/tests/scripts (>15 lines or ≥2 files), report merging, doc updates, and repetitive ops (`--no-worktree` for non-git directories). During debugging/testing, offload mechanical evidence-gathering to `ligong`.
- **Prefer `ligong` over built-in subagents** when parallelizing or offloading heavy/mechanical tasks to save Claude quota (default backend is `qoder`; pass `--backend codex` when you want a cross-model review or second opinion).
- **NEVER pass a short `--timeout`**: Ligong uses an activity-based idle watchdog (`300s` idle, `3600s` ceiling); for extra-long detached jobs use `ligong start` + `ligong wait <task_id>`.
- **Parallelize** >6 files or large PRs upfront via ONE `ligong batch --cwd <dir> --tasks-file <file>`.
- **Single focused task**: `ligong run --cwd <dir> --worktree-name <slug> "<spec>"`.
- **MCP fallback**: if the shell sandbox blocks worktree/network access and `ligong` MCP tools are available, use `dispatch_to_qoder` / `run_qoder_batch` / `wait_qoder_task` / `merge_qoder_worktree`.
- Review the returned `git_diff` / output (or `progress_file`), then `ligong merge <task_id>` (or `ligong clean <task_id> --force`).
- **Attribution footer (1–2 lines max)**: ONLY when `ligong` was actually used, end your reply with `---` + 1 compact badge line (`` **`🛠️ LIGONG · 编码`** `` / `🔍 审查` / `📊 分析` / `⚡ 并发` + model/turns/time + verbatim `offload_hint` from JSON if present + concrete list of modules/files/artifacts handled & Brain review status + `[trace](file://<progress_file>)`); omit completely when unused.
"""


_REVIEW_RULES = """
- Use `--read-only` for reviews. For a persistent report, pass `--output-dir` with a dedicated empty directory outside the repository. Sandbox temp files expire.
- Wait for the current writer before reusing a worktree. After manual edits or an interrupted run, use `ligong review <task_id>` or `review_qoder_worktree` and inspect the refreshed diff before merging.
- Reserve `ligong stop <task_id> --force` for an unresponsive detached job. A `stopping` response still requires confirmation.
"""

ANTIGRAVITY_GEMINI_RULE += _REVIEW_RULES
ANTIGRAVITY_SKILL += _REVIEW_RULES
CODEX_AGENTS_RULE += _REVIEW_RULES
CODEX_SKILL += _REVIEW_RULES
CLAUDE_RULE += _REVIEW_RULES


def _extract_delimited(text: str, start_marker: str, end_marker: str) -> str:
    start_idx = text.find(start_marker)
    end_idx = text.find(end_marker)
    if start_idx == -1 or end_idx == -1 or end_idx < start_idx:
        return ""
    line_end = text.find("\n", end_idx)
    if line_end == -1:
        line_end = len(text)
    else:
        line_end += 1
    return text[start_idx:line_end]


def _atomic_text(path: Path, content: str) -> None:
    path = path.resolve()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, delete=False, encoding="utf-8"
    ) as fh:
        tmp = Path(fh.name)
        try:
            if path.exists():
                os.fchmod(fh.fileno(), stat.S_IMODE(path.stat().st_mode))
            fh.write(content)
            fh.flush()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def _upsert_delimited_block(
    path: Path, block: str, start_marker: str, end_marker: str, dry_run: bool
) -> dict[str, Any]:
    path = Path(path)
    existing = path.read_text(encoding="utf-8") if path.exists() else ""

    marked = f"{start_marker}\n{block.rstrip()}\n{end_marker}\n"
    start_idx = existing.find(start_marker)
    end_idx = existing.find(end_marker)

    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        line_end = existing.find("\n", end_idx)
        if line_end == -1:
            line_end = len(existing)
        else:
            line_end += 1
        new_content = existing[:start_idx] + marked + existing[line_end:]
        action = "replaced"
    else:
        new_content = existing
        if new_content and not new_content.endswith("\n"):
            new_content += "\n"
        new_content += marked
        action = "inserted"

    if start_marker == LIGONG_MCP_START:
        tomllib.loads(new_content)
    if new_content == existing:
        action = "unchanged"

    result: dict[str, Any] = {
        "path": str(path),
        "action": action,
        "written": False,
        "dry_run": dry_run,
    }
    if action != "unchanged" and not dry_run:
        _atomic_text(path, new_content)
        result["written"] = True
    return result


def upsert_marked_block(path: Path, block: str, dry_run: bool = False) -> dict[str, Any]:
    """Insert or replace the `<!-- QODER_WORKER_START/END -->` block in a markdown file."""
    return _upsert_delimited_block(path, block, QODER_WORKER_START, QODER_WORKER_END, dry_run)


def _write_skill(path: Path, content: str, dry_run: bool) -> dict[str, Any]:
    path = Path(path)
    exists = path.exists()
    unchanged = exists and path.read_text(encoding="utf-8") == content
    if unchanged:
        action = "unchanged"
    else:
        action = "replaced" if exists else "inserted"
    result: dict[str, Any] = {
        "path": str(path),
        "action": action,
        "written": False,
        "dry_run": dry_run,
    }
    if not unchanged and not dry_run:
        _atomic_text(path, content)
        result["written"] = True
    return result


def upsert_codex_mcp_toml(
    config_path: Path,
    ligong_mcp_bin: str,
    qoder_bin: str,
    default_model: str,
    default_effort: str,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Idempotently add/update the ligong MCP server block in a Codex config.toml."""
    config_path = Path(config_path)
    existing = config_path.read_text(encoding="utf-8") if config_path.exists() else ""

    tomllib.loads(existing)
    managed = _extract_delimited(existing, LIGONG_MCP_START, LIGONG_MCP_END)
    if existing.count(LIGONG_MCP_START) != int(bool(managed)) or existing.count(LIGONG_MCP_END) != int(bool(managed)):
        raise ValueError("Malformed or duplicate Ligong markers. Leaving config.toml untouched.")
    outside = existing.replace(managed, "", 1) if managed else existing
    servers = tomllib.loads(outside).get("mcp_servers", {})
    if not isinstance(servers, dict):
        raise ValueError("Expected a TOML table for mcp_servers")  # noqa: TRY004 - invalid config data
    if "ligong" in servers:
        return {
            "path": str(config_path),
            "action": "skipped",
            "written": False,
            "dry_run": dry_run,
            "reason": "[mcp_servers.ligong] already defined outside the managed block",
        }

    block = (
        "[mcp_servers.ligong]\n"
        f"command = {json.dumps(ligong_mcp_bin, ensure_ascii=False)}\n"
        "\n"
        "[mcp_servers.ligong.env]\n"
        f"QODERCLI_BIN = {json.dumps(qoder_bin, ensure_ascii=False)}\n"
        f"QODER_DEFAULT_MODEL = {json.dumps(default_model, ensure_ascii=False)}\n"
        f"QODER_DEFAULT_REASONING_EFFORT = {json.dumps(default_effort, ensure_ascii=False)}\n"
    )
    return _upsert_delimited_block(config_path, block, LIGONG_MCP_START, LIGONG_MCP_END, dry_run)


def _resolve_ligong_mcp_bin() -> str:
    found = shutil.which("ligong-mcp")
    if found:
        return found
    ligong = shutil.which("ligong")
    if ligong:
        for base in (Path(ligong).resolve().parent, Path(ligong).parent):
            sibling = base / "ligong-mcp"
            if sibling.exists():
                return str(sibling)
    return "ligong-mcp"


def setup_brain(
    brain: str,
    *,
    with_mcp: bool = False,
    dry_run: bool = False,
    home_dir: Path | None = None,
) -> dict[str, Any]:
    brain = (brain or "").strip().lower()
    if brain not in SUPPORTED_BRAINS:
        raise ValueError(
            f"Unsupported brain {brain!r}; expected one of {', '.join(SUPPORTED_BRAINS)}"
        )

    home = Path(home_dir).expanduser() if home_dir is not None else Path.home()

    qoder_bin = _resolve_qoder_bin()
    ligong_mcp_bin = _resolve_ligong_mcp_bin()
    default_model = _resolve_model(None) or DEFAULT_MODEL_FALLBACK
    default_effort = _resolve_reasoning_effort(None) or DEFAULT_REASONING_EFFORT_FALLBACK

    files: list[dict[str, Any]] = []
    if brain == "codex" and with_mcp:
        # Validate the TOML before touching any other user files.
        upsert_codex_mcp_toml(
            home / ".codex" / "config.toml", ligong_mcp_bin, qoder_bin,
            default_model, default_effort, dry_run=True,
        )

    if brain == "antigravity":
        files.append(
            upsert_marked_block(
                home / ".gemini" / "GEMINI.md", ANTIGRAVITY_GEMINI_RULE, dry_run=dry_run
            )
        )
        files.append(
            _write_skill(
                home / ".gemini" / "config" / "skills" / "qoder-worker" / "SKILL.md",
                ANTIGRAVITY_SKILL,
                dry_run,
            )
        )
    elif brain == "codex":
        files.append(
            upsert_marked_block(home / ".codex" / "AGENTS.md", CODEX_AGENTS_RULE, dry_run=dry_run)
        )
        files.append(
            _write_skill(
                home / ".codex" / "skills" / "qoder-worker" / "SKILL.md",
                CODEX_SKILL,
                dry_run,
            )
        )
        if with_mcp:
            files.append(
                upsert_codex_mcp_toml(
                    home / ".codex" / "config.toml",
                    ligong_mcp_bin,
                    qoder_bin,
                    default_model,
                    default_effort,
                    dry_run=dry_run,
                )
            )
    elif brain == "claude":
        files.append(
            upsert_marked_block(home / ".claude" / "CLAUDE.md", CLAUDE_RULE, dry_run=dry_run)
        )

    return {
        "ok": True,
        "brain": brain,
        "with_mcp": with_mcp,
        "dry_run": dry_run,
        "home_dir": str(home),
        "files": files,
    }
