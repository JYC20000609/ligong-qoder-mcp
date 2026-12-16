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
## Ligong (`ligong` CLI) — Architect / Worker Orchestration

- **Plan → Route → Verify → Escalate** (judge by cognitive tier, context volume & rework risk — never by rigid line counts):
  - **Architect (Brain — keep)**: ambiguous requirements, architecture trade-offs, complex cross-system root-cause reasoning, subtle/high-rework-risk core logic, final diff review, high-risk live/external ops, and quick inline actions where worker cold-start overhead isn't worth it.
  - **Scouter (`ligong --read-only` — offload heavy context)**: cross-repo/multi-branch version & diff audits, codebase/PR/config reviews, large log/metric digging — digest noisy context in isolation and return compact conclusions.
  - **Editor / Builder (`ligong run` / `ligong batch` — offload clear execution)**: once Brain defines the spec & acceptance checks, weigh offloading multi-file implementation, refactoring, test/CI fix loops, verification/repro scripts, and report/doc drafting (`--no-worktree` for non-git dirs) — even if Brain already read the files during planning, don't default to bulk inline edits out of inertia; keep quick small tweaks or tight interactive/visual iterations on Brain.
- **Run**: Single → `run_command(WaitMsBeforeAsync=500)` with `ligong run --cwd <dir> --worktree-name <slug> "<spec>"` (or `--read-only` / `--no-worktree`; `--backend codex` only for cross-model review; `ligong start` + `ligong wait <task_id>` for extra-long detached jobs). Parallel/multi-part → `ligong batch --cwd <dir> --tasks-file <file>`. ZERO polling/timers; NEVER pass short `--timeout`; never delegate heavy native builds. Land via `ligong merge <task_id>` (or `ligong clean <task_id> --force`).
- **Stall Escalation**: if a worker stalls (`turns_completed == 0`), drifts off-spec, or still fails after 1 `resume_hint` pass, stop retrying and escalate back to Brain immediately.
- **Footer (ONLY when `ligong` was used)**: end reply with `---` + 1 compact badge line:
  `` **`⚡ LIGONG · 并发`** `Qwen4-Max · 3路 22轮/48s · 本轮省 ~38.1k tok (~62%)` — <具体列出 Ligong 负责的模块/文件/产物与大脑复核结论，20–50字> · [trace](file://<progress_file>) ``
  (icons: `🛠️` 编码 / `🔍` 审查 / `📊` 分析 / `⚡` 并发; copy `offload_hint` verbatim from JSON, omit token segment if absent; omit footer completely when unused).
"""

ANTIGRAVITY_SKILL = """\
---
name: qoder-worker
description: Architect/Worker delegation via `ligong` CLI — offload bounded execution (Editor) and heavy read-only context digestion (Scouter) to local `qodercli` while keeping high-tier reasoning on Brain.
---

# qoder-worker

Use an **Architect (Brain) + Scouter/Editor (Ligong)** workflow to save primary Brain quota without sacrificing quality or triggering rework.

## Routing principles (Plan → Route → Verify → Escalate)
- **Keep on Brain (Architect)**: ambiguous specs, architecture trade-offs, complex cross-system root-cause reasoning, subtle/high-rework-risk logic, final diff review, high-risk live ops, and fast inline actions where worker startup overhead outweighs benefit.
- **Delegate as Scouter (`--read-only`)**: high-volume read-only investigation — multi-repo/branch version & diff audits, PR/codebase/config reviews, large log/metric analysis — so noisy context stays out of Brain's window.
- **Delegate as Editor (`ligong run` / `ligong batch`)**: once the approach and acceptance criteria are clear, weigh offloading multi-file implementation, refactoring, test/CI fix loops, verification scripts, and report/doc drafting (even if Brain already read the files during planning, avoid bulk inline edits out of inertia; keep quick small tweaks or tight visual iterations on Brain). Prefer `ligong` over built-in subagents.

## How to delegate
1. Single bounded task — run in background via `run_command` (`WaitMsBeforeAsync=500`):
   `ligong run --cwd <dir> --worktree-name <slug> "<spec>"` (pin exact target files + 1–2 reference files + verification command; use `--read-only` for scouting/reviews, `--no-worktree` for non-git dirs, `ligong start` + `ligong wait <task_id>` for extra-long detached jobs).
2. Parallel / multi-module work — write a tasks JSON, then run ONE `ligong batch --cwd <dir> --tasks-file <file>`.
3. Verify `git_diff` / output, then `ligong merge <task_id>` (or `ligong clean <task_id> --force`).

## Guardrails & Escalation
- NEVER pass a short `--timeout` (activity watchdog: 300s idle / 3600s max); NEVER use polling/timers; NEVER delegate heavy multi-minute native builds.
- **Stall Escalation**: on stall/timeout inspect `progress_file` and run `resume_hint` at most once; if `turns_completed == 0` or the worker drifts/fails after 1 retry, take over on Brain immediately.
- ONLY when `ligong` was used, end your reply with `---` + 1 compact badge line (`` **`🛠️ LIGONG · 编码`** `` / `🔍 审查` / `📊 分析` / `⚡ 并发` + model/turns/time + verbatim `offload_hint` from JSON if present + concrete list of modules/files/artifacts handled & Brain review status + `[trace](file://<progress_file>)`); omit completely when unused.
"""

CODEX_AGENTS_RULE = """\
## Ligong (`ligong` CLI) — Architect / Worker Orchestration

- **Plan → Route → Verify → Escalate** (judge by cognitive tier, context volume & rework risk — never by rigid line counts):
  - **Architect (Brain — keep)**: ambiguous requirements, architecture trade-offs, complex cross-system root-cause reasoning, subtle/high-rework-risk core logic, final diff review, high-risk live ops, and quick inline actions where worker cold-start overhead isn't worth it.
  - **Scouter (`ligong --read-only` — offload heavy context)**: cross-repo/multi-branch version & diff audits, codebase/PR/config reviews, large log/metric digging — digest noisy context in isolation and return compact conclusions.
  - **Editor / Builder (`ligong run` / `ligong batch` — offload clear execution)**: once Brain defines the spec & acceptance checks, weigh offloading multi-file implementation, refactoring, test/CI fix loops, verification scripts, and report/doc drafting (`--no-worktree` for non-git dirs) using default `qoder` backend (never `--backend codex` unless explicitly requested) — even if Brain already read the files during planning, avoid bulk inline edits out of inertia; keep quick small tweaks on Brain.
- **Run**: Single → `ligong run --cwd <dir> --worktree-name <slug> "<spec>"` (or `--read-only` / `--no-worktree`; `ligong start` + `ligong wait <task_id>` for extra-long detached jobs). Parallel/multi-part → `ligong batch --cwd <dir> --tasks-file <file>`. MCP fallback: `dispatch_to_qoder` / `run_qoder_batch` / `wait_qoder_task` / `merge_qoder_worktree`. NEVER pass short `--timeout`; never delegate heavy native builds.
- **Stall Escalation**: if a worker stalls (`turns_completed == 0`), drifts off-spec, or still fails after 1 `resume_hint` pass, stop retrying and escalate back to Brain immediately.
- **Footer (ONLY when `ligong` was used)**: end reply with `---` + 1 compact badge line:
  `` **`⚡ LIGONG · 并发`** `Qwen4-Max · 3路 22轮/48s · 本轮省 ~38.1k tok (~62%)` — <具体列出 Ligong 负责的模块/文件/产物与大脑复核结论，20–50字> · [trace](file://<progress_file>) ``
  (icons: `🛠️` 编码 / `🔍` 审查 / `📊` 分析 / `⚡` 并发; copy `offload_hint` verbatim from JSON, omit token segment if absent; omit footer completely when unused).
"""

CODEX_SKILL = """\
---
name: qoder-worker
description: Architect/Worker delegation via `ligong` CLI — offload bounded execution (Editor) and heavy read-only context digestion (Scouter) to local `qodercli` instead of spawning Codex subagents.
---

# qoder-worker

Use an **Architect (Codex Brain) + Scouter/Editor (Ligong / Qoder)** workflow to save Codex quota without sacrificing quality or triggering rework.

## Routing principles (Plan → Route → Verify → Escalate)
- **Keep on Brain (Architect)**: ambiguous specs, architecture trade-offs, complex cross-system root-cause reasoning, subtle/high-rework-risk logic, final diff review, high-risk live ops, and fast inline actions where worker startup overhead outweighs benefit.
- **Delegate as Scouter (`--read-only`)**: high-volume read-only investigation — multi-repo/branch version & diff audits, PR/codebase/config reviews, large log/metric analysis.
- **Delegate as Editor (`ligong run` / `ligong batch`)**: bounded implementation, refactoring, tests, verification scripts, and report/doc drafting once the approach and acceptance criteria are clear. Prefer `ligong` over Codex built-in subagents (keep default `qoder` backend).

## How to delegate
1. Single bounded task:
   `ligong run --cwd <dir> --worktree-name <slug> "<spec>"` (use `--read-only` for scouting/reviews, `--no-worktree` for non-git dirs, `ligong start` + `ligong wait <task_id>` for extra-long detached jobs).
2. Parallel / multi-module work:
   `ligong batch --cwd <dir> --tasks-file <file>`
3. Review returned `git_diff` / output, then `ligong merge <task_id>` (or `ligong clean <task_id> --force`).

## MCP fallback
If the shell sandbox blocks network/worktree access and `ligong` MCP tools are available, use `dispatch_to_qoder` / `run_qoder_batch` / `wait_qoder_task` / `merge_qoder_worktree`.

## Guardrails & Escalation
- NEVER pass a short `--timeout` (activity watchdog: 300s idle / 3600s max); NEVER delegate heavy multi-minute native builds.
- **Stall Escalation**: on stall/timeout inspect `progress_file` and run `resume_hint` at most once; if `turns_completed == 0` or the worker drifts/fails after 1 retry, take over on Brain immediately.
- ONLY when `ligong` was used, end your reply with `---` + 1 compact badge line (`` **`🛠️ LIGONG · 编码`** `` / `🔍 审查` / `📊 分析` / `⚡ 并发` + model/turns/time + verbatim `offload_hint` from JSON if present + concrete list of modules/files/artifacts handled & Brain review status + `[trace](file://<progress_file>)`); omit completely when unused.
"""

CLAUDE_RULE = """\
## Ligong (Qoder Worker) Delegation

- **Architect / Worker orchestration (Plan → Route → Verify → Escalate)**: judge by cognitive tier, context volume & rework risk rather than rigid line counts. Keep ambiguous design, complex root-cause reasoning, subtle/high-rework-risk logic, final review, high-risk live ops, and fast inline actions on Brain; delegate **Scouter** work (`--read-only`: multi-repo/branch diff audits, PR/config reviews, large log digging) and well-specified **Editor** work (`ligong run` / `ligong batch`: implementation, refactoring, tests, scripts, reports; `--no-worktree` for non-git dirs) to `ligong` CLI (`Qwen4-Max` + `max`).
- **Prefer `ligong` over built-in subagents** when parallelizing or offloading heavy/bounded tasks (default backend is `qoder`; pass `--backend codex` only for cross-model review).
- **Guardrails & Escalation**: NEVER pass a short `--timeout` (300s idle / 3600s ceiling); use `ligong start` + `ligong wait <task_id>` for extra-long detached jobs; MCP fallback: `dispatch_to_qoder` / `run_qoder_batch` / `wait_qoder_task` / `merge_qoder_worktree`; land via `ligong merge <task_id>` (or `ligong clean <task_id> --force`). If a worker stalls (`turns_completed == 0`) or fails after 1 `resume_hint` retry, escalate back to Brain immediately.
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
