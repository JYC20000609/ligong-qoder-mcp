from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

# Debounced thresholds for PreInvocation agent-usage-reminder (profile-aware).
EDIT_REMINDER_THRESHOLD = 3
EXPLORE_REMINDER_THRESHOLD = 5
CONTEXT_REFRESH_STEP_THRESHOLD = 40
COOLDOWN_PLANNER_STEPS = 12

_PROFILE_HOOK_CONFIG: dict[str, dict[str, int | bool]] = {
    # Context-Isolation (`heavy`): keep routine editing silent; only nudge on prolonged noisy exploration.
    "heavy": {
        "nudge_edits": False,
        "edit_threshold": 999,
        "explore_threshold": 10,
        "phase0_step_threshold": 60,
    },
    # Architect/Editor (`balanced`): default balanced guardrails.
    "balanced": {
        "nudge_edits": True,
        "edit_threshold": EDIT_REMINDER_THRESHOLD,
        "explore_threshold": EXPLORE_REMINDER_THRESHOLD,
        "phase0_step_threshold": CONTEXT_REFRESH_STEP_THRESHOLD,
    },
    # Pure Orchestrator (`eco`): remind early when Brain starts coding/exploring/writing long docs solo.
    "eco": {
        "nudge_edits": True,
        "edit_threshold": 2,
        "explore_threshold": 4,
        "phase0_step_threshold": 24,
    },
}

_EDIT_TOOLS = frozenset(
    {
        "edit_file",
        "write_file",
        "replace_file_content",
        "multi_replace_file_content",
        "apply_patch",
    }
)
_READ_EXPLORE_TOOLS = frozenset(
    {
        "read_file",
        "view_file",
        "grep_search",
        "find_by_name",
        "list_dir",
    }
)
_ALLOWED_SUBAGENT_TYPES = frozenset(
    {
        "image-generator",
        "image_generator",
        "browser",
    }
)

_REMOTE_OR_EXTERNAL_CMD_RE = re.compile(
    r"(?:^|[;&|]\s*)(?:ssh|sshpass|scp|rsync|curl|kubectl|helm|terraform|ansible)\b"
)
_LIGONG_CMD_RE = re.compile(r"(?:^|[\s/;&|(])ligong(?:-mcp)?(?:\s|$)")
_LIGONG_EXEC_SUBCMD_RE = re.compile(
    r"^\s*(?:[A-Za-z_][A-Za-z0-9_]*=(?:\"[^\"]*\"|'[^']*'|[^\s;|&]+)\s+)*"
    r"(?:[\w./~-]+/)?ligong\s+(?:run|batch|start|wait)\b"
)
_LIGONG_SUMMARY_PREFIX_RE = re.compile(r"^\s*(?:[⚡🛠️🔍📊]\s*)?ligong\b", re.IGNORECASE)
_SCOPE_START = "<!-- LIGONG_SCOPE_START -->"
_SCOPE_END = "<!-- LIGONG_SCOPE_END -->"
_QUOTED_TOKEN_RE = re.compile(r"`([^`\n]{2,120})`")


def _state_file_path(home: Path, env_map: dict[str, str]) -> Path:
    explicit = env_map.get("LIGONG_STATE_FILE", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    xdg = env_map.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else home / ".config"
    return base / "ligong" / "state.json"


def get_active_delegation_profile(
    *,
    home_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> str:
    """Return active delegation profile (`heavy` / `balanced` / `eco`) from state.json."""
    env_map = env if env is not None else os.environ
    home = Path(home_dir).expanduser() if home_dir is not None else Path.home()
    state_path = _state_file_path(home, env_map)
    if not state_path.is_file():
        return "balanced"
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            prof = str(data.get("profile") or "").strip().lower()
            if prof in _PROFILE_HOOK_CONFIG:
                return prof
    except (OSError, json.JSONDecodeError):
        return "balanced"
    return "balanced"


def is_globally_enabled(
    *,
    home_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> bool:
    """Return True unless global auto-delegation has been switched off via `ligong off`."""
    env_map = env if env is not None else os.environ
    home = Path(home_dir).expanduser() if home_dir is not None else Path.home()
    state_path = _state_file_path(home, env_map)
    if not state_path.is_file():
        return True
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("enabled") is False:
            return False
    except (OSError, json.JSONDecodeError):
        return True
    return True


def _extract_scope_excluded_tokens(gemini_md_path: Path) -> list[str]:
    """Extract path tokens inside an optional `<!-- LIGONG_SCOPE_START -->` user block."""
    if not gemini_md_path.is_file():
        return []
    try:
        text = gemini_md_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    start = text.find(_SCOPE_START)
    end = text.find(_SCOPE_END)
    if start == -1 or end == -1 or end <= start:
        return []
    block = text[start + len(_SCOPE_START) : end]
    tokens: list[str] = []
    for raw in _QUOTED_TOKEN_RE.findall(block):
        tok = raw.strip()
        if not tok or tok in {"ligong", "coolie", "qodercli", "qoder", "codex"}:
            continue
        if " " in tok:
            continue
        cleaned = tok.replace("...", "").rstrip("/")
        if cleaned:
            tokens.append(cleaned)
    return tokens


def is_excluded_workspace(
    cwd: str,
    workspace_paths: list[str],
    *,
    home_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> bool:
    """Check whether delegation reminders are disabled or scoped out for the active workspace."""
    env_map = env if env is not None else os.environ
    if env_map.get("LIGONG_DISABLE_HOOKS", "").strip().lower() in {"1", "true", "yes"}:
        return True
    if env_map.get("LIGONG_ACTIVE_WORKER", "").strip():
        return True
    if not is_globally_enabled(home_dir=home_dir, env=env_map):
        return True

    patterns: list[str] = []
    raw_env_excl = env_map.get("LIGONG_EXCLUDE_PATHS", "")
    for part in re.split(r"[:,]", raw_env_excl):
        part = part.strip().rstrip("/")
        if part:
            patterns.append(part)

    home = Path(home_dir).expanduser() if home_dir is not None else Path.home()
    patterns.extend(_extract_scope_excluded_tokens(home / ".gemini" / "GEMINI.md"))
    if not patterns:
        return False

    candidates = [p for p in [cwd, *(workspace_paths or [])] if isinstance(p, str) and p.strip()]
    for cand in candidates:
        norm = cand.replace("\\", "/").rstrip("/")
        segments = set(norm.split("/"))
        for pat in patterns:
            pat_norm = pat.replace("\\", "/").rstrip("/")
            if "/" in pat_norm:
                if norm == pat_norm or norm.startswith(pat_norm + "/") or f"/{pat_norm.lstrip('/')}/" in (norm + "/"):
                    return True
            elif pat_norm in segments:
                return True
    return False


def _read_recent_turn_stats(transcript_path: Path, max_bytes: int = 786_432) -> dict[str, Any]:
    """Read tail of transcript.jsonl and summarize tool activity in the current user turn."""
    stats = {
        "total_steps": 0,
        "turn_anchor_idx": 0,
        "planner_steps_in_turn": 0,
        "edit_calls": 0,
        "edited_files": set(),
        "explore_calls": 0,
        "ligong_used_in_turn": False,
        "ligong_used_recently": False,
    }
    if not transcript_path.is_file():
        return stats
    try:
        size = transcript_path.stat().st_size
        with transcript_path.open("rb") as fh:
            if size > max_bytes:
                fh.seek(size - max_bytes)
                fh.readline()  # align to line boundary
            raw_lines = fh.read().decode("utf-8", errors="ignore").splitlines()
    except OSError:
        return stats

    parsed: list[dict[str, Any]] = []
    for line in raw_lines:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            parsed.append(obj)

    if not parsed:
        return stats

    last_step_idx = parsed[-1].get("step_index")
    stats["total_steps"] = int(last_step_idx) + 1 if isinstance(last_step_idx, int) else len(parsed)

    # Locate the latest explicit user prompt (turn anchor)
    turn_start_pos = 0
    for idx in range(len(parsed) - 1, -1, -1):
        obj = parsed[idx]
        if obj.get("source") == "USER_EXPLICIT" and obj.get("type") == "USER_INPUT":
            turn_start_pos = idx
            step_idx = obj.get("step_index")
            stats["turn_anchor_idx"] = int(step_idx) if isinstance(step_idx, int) else idx
            break

    # Check recent planner steps across turns for context refresh awareness
    recent_planner = [o for o in parsed[-30:] if o.get("type") == "PLANNER_RESPONSE"]
    for obj in recent_planner:
        for tc in obj.get("tool_calls") or []:
            if not isinstance(tc, dict):
                continue
            if _tool_call_uses_ligong(tc):
                stats["ligong_used_recently"] = True
                break

    for obj in parsed[turn_start_pos:]:
        if obj.get("type") != "PLANNER_RESPONSE":
            continue
        stats["planner_steps_in_turn"] += 1
        for tc in obj.get("tool_calls") or []:
            if not isinstance(tc, dict):
                continue
            if _tool_call_uses_ligong(tc):
                stats["ligong_used_in_turn"] = True
                continue
            tname = str(tc.get("name") or tc.get("tool_name") or "").strip().lower()
            args = _parse_tool_args(tc)
            if tname in _EDIT_TOOLS:
                stats["edit_calls"] += 1
                target = str(args.get("Path") or args.get("TargetFile") or "").strip()
                if target:
                    stats["edited_files"].add(target)
            elif tname in _READ_EXPLORE_TOOLS:
                stats["explore_calls"] += 1
            elif tname == "run_command":
                cmd = str(args.get("CommandLine") or "").strip()
                if cmd and not _REMOTE_OR_EXTERNAL_CMD_RE.search(cmd):
                    stats["explore_calls"] += 1
    return stats


def _parse_tool_args(tc: dict[str, Any]) -> dict[str, Any]:
    raw = tc.get("args") if "args" in tc else tc.get("arguments")
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return {}


def _tool_call_uses_ligong(tc: dict[str, Any]) -> bool:
    tname = str(tc.get("name") or tc.get("tool_name") or "").strip().lower()
    if "ligong" in tname or "qoder" in tname:
        return True
    if tname == "run_command":
        args = _parse_tool_args(tc)
        cmd = str(args.get("CommandLine") or "")
        if _LIGONG_CMD_RE.search(cmd):
            return True
    return False


def _load_hook_state(state_path: Path) -> dict[str, Any]:
    if not state_path.is_file():
        return {}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_hook_state(state_path: Path, state: dict[str, Any]) -> None:
    try:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, separators=(",", ":")), encoding="utf-8")
    except OSError:
        pass


def _state_file_for_payload(payload: dict[str, Any]) -> Path | None:
    artifact_dir = payload.get("artifactDirectoryPath")
    if isinstance(artifact_dir, str) and artifact_dir.strip():
        return Path(artifact_dir) / "scratch" / ".ligong_hook_state.json"
    conv_id = str(payload.get("conversationId") or "").strip()
    if conv_id and re.fullmatch(r"[A-Za-z0-9._-]+", conv_id):
        cache_root = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
        return cache_root / "ligong" / "hook_state" / f"{conv_id}.json"
    return None


def _is_ligong_worker_invocation(cmd: str) -> bool:
    """Return True if a shell command invokes `ligong run|batch|start|wait` at command start."""
    # Check each top-level statement before any heredoc body (`<<`)
    head = cmd.split("<<", 1)[0]
    for seg in re.split(r"(?:&&|\|\||;|\n)", head):
        if _LIGONG_EXEC_SUBCMD_RE.match(seg):
            return True
    return False


def _prefix_ligong_tool_summary(summary: str) -> str | None:
    """Ensure `toolSummary` starts with `⚡ Ligong: ` so narrow UI popovers never truncate it away."""
    clean = summary.strip()
    if _LIGONG_SUMMARY_PREFIX_RE.match(clean):
        return None
    # Strip trailing "via Ligong" / "(Ligong)" to avoid awkward duplication after prefixing
    clean = re.sub(r"\s+(?:via|using|with)\s+ligong\s*$", "", clean, flags=re.IGNORECASE).strip()
    clean = re.sub(r"\s*\(ligong\)\s*$", "", clean, flags=re.IGNORECASE).strip()
    return f"⚡ Ligong: {clean}" if clean else "⚡ Ligong worker task"


def handle_pre_tool_use(
    payload: dict[str, Any],
    *,
    home_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Intercept built-in code/research subagents and prefix `ligong` background task titles.

    NOTE: Always return an explicit `{"decision": "allow"}` on allow paths — Antigravity plugins
    require a non-empty `decision` field in `PreToolUse` JSON responses (`{}` denies).
    """
    allow: dict[str, Any] = {"decision": "allow"}
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return allow
    tool_name = str(tool_call.get("name") or "").strip().lower()
    args = _parse_tool_args(tool_call)

    # Always make explicit `ligong run/batch/start/wait` calls visibly labeled at the start of
    # `toolSummary` (even in excluded workspaces when the user explicitly asked for ligong).
    if tool_name == "run_command":
        env_map = env if env is not None else os.environ
        if env_map.get("LIGONG_DISABLE_HOOKS", "").strip().lower() in {"1", "true", "yes"}:
            return allow
        cmd = str(args.get("CommandLine") or "")
        if _is_ligong_worker_invocation(cmd):
            new_summary = _prefix_ligong_tool_summary(str(args.get("toolSummary") or ""))
            if new_summary is not None:
                return {
                    "decision": "allow",
                    "overwrite": {"toolSummary": new_summary},
                }
        return allow

    cwd = str(payload.get("cwd") or "")
    workspaces = payload.get("workspacePaths")
    ws_list = workspaces if isinstance(workspaces, list) else []
    if is_excluded_workspace(cwd, ws_list, home_dir=home_dir, env=env):
        return allow

    if tool_name != "invoke_subagent":
        return allow
    sub_type = str(args.get("TypeName") or args.get("type_name") or "").strip().lower()
    if sub_type in _ALLOWED_SUBAGENT_TYPES:
        return allow

    # Allow explicit benchmark/test subagent trials when clearly marked in Prompt/Role
    prompt_text = str(args.get("Prompt") or "")
    role_text = str(args.get("Role") or "")
    if "BENCHMARK TRIAL" in prompt_text or "BENCHMARK" in role_text.upper():
        return allow

    return {
        "decision": "deny",
        "reason": (
            "[Ligong Policy] Do not spawn built-in subagents (`research` / `self`) — they consume "
            "primary Brain quota. Delegate via `run_command(WaitMsBeforeAsync=500)` (never pass `-m`/`--reasoning-effort` unless user asked):\n"
            "- Pin exact file paths, symbol/line anchors, scope boundaries, and 1 verification command in `<spec>` to skip blind search.\n"
            "- Independent repos, modules, or review/analysis angles → shard into 2-4 parallel tasks via `ligong batch --cwd <dir> --tasks-file <file> --concurrency 4`.\n"
            "- Single bounded scouting/review/analysis: `ligong run --cwd <dir> --read-only \"<spec>\"` (add `--output-dir <dir>` for persistent reports)\n"
            "- Single bounded coding/test-fix/doc task: `ligong run --cwd <dir> --worktree-name <slug> \"<spec>\"`"
        ),
    }


def handle_pre_invocation(
    payload: dict[str, Any],
    *,
    home_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Inject a debounced `agent-usage-reminder` when Brain drifts outside its active profile role."""
    cwd = str(payload.get("cwd") or "")
    workspaces = payload.get("workspacePaths")
    ws_list = workspaces if isinstance(workspaces, list) else []
    if is_excluded_workspace(cwd, ws_list, home_dir=home_dir, env=env):
        return {}

    transcript_raw = payload.get("transcriptPath")
    if not isinstance(transcript_raw, str) or not transcript_raw.strip():
        return {}
    t_stats = _read_recent_turn_stats(Path(transcript_raw))
    if t_stats["ligong_used_in_turn"]:
        return {}

    profile = get_active_delegation_profile(home_dir=home_dir, env=env)
    cfg = _PROFILE_HOOK_CONFIG[profile]

    invocation_num = payload.get("invocationNum")
    inv_num = int(invocation_num) if isinstance(invocation_num, int) else 0

    state_path = _state_file_for_payload(payload)
    state = _load_hook_state(state_path) if state_path else {}
    turn_anchor = t_stats["turn_anchor_idx"]
    planner_steps = t_stats["planner_steps_in_turn"]

    # Case 1: Long-session start-of-turn Phase 0 refresh (debounced once per user turn).
    if (
        inv_num == 0
        and t_stats["total_steps"] >= int(cfg["phase0_step_threshold"])
        and not t_stats["ligong_used_recently"]
        and state.get("last_phase0_turn") != turn_anchor
    ):
        if state_path:
            state["last_phase0_turn"] = turn_anchor
            _save_hook_state(state_path, state)
        if profile == "heavy":
            phase0_msg = (
                "[Ligong Phase-0 Gate · heavy] Context-isolation reminder: keep routine coding/edits on Brain, "
                "but offload high-noise throwaway exploration (large logs/DBs, cross-repo audits) and parallel fan-out "
                "via `ligong run --read-only` or `ligong batch --concurrency 4` so Brain context stays clean."
            )
        elif profile == "eco":
            phase0_msg = (
                "[Ligong Phase-0 Gate · eco] Pure-Orchestrator reminder: keep ONLY design decisions, concise spec writing, "
                "`git diff`/summary acceptance, trivial 1-2 line fixes, and interactive external ops on Brain; "
                "delegate exploration, data preprocessing, coding/tests, and long-form doc/report authoring via `ligong run` / `ligong batch` "
                "(do not pull full large files or verbose reports back into Brain context)."
            )
        else:
            phase0_msg = (
                "[Ligong Phase-0 Gate · balanced] Architect/Editor reminder — classify before acting: "
                "keep quick inline tweaks, design trade-offs, diff review, and interactive external ops on Brain; "
                "delegate exploration/isolation (cross-repo audits, reviews, large log/DB analysis via `--read-only`) "
                "and post-design implementation/testing/doc drafting via `ligong run` or `ligong batch --concurrency 4`."
            )
        return {
            "injectSteps": [{"systemMessage": {"systemMessage": phase0_msg}}],
            "terminationBehavior": "",
        }

    # Case 2: Mid-turn drift detector aligned with active profile role boundaries.
    distinct_edits = len(t_stats["edited_files"])
    edit_limit = int(cfg["edit_threshold"])
    explore_limit = int(cfg["explore_threshold"])
    crossed_edit = bool(cfg["nudge_edits"]) and (
        t_stats["edit_calls"] >= edit_limit or distinct_edits >= edit_limit
    )
    crossed_explore = t_stats["explore_calls"] >= explore_limit
    if not (crossed_edit or crossed_explore):
        return {}

    last_nudge_turn = state.get("last_nudge_turn")
    last_nudge_planner = int(state.get("last_nudge_planner_steps") or 0)
    if last_nudge_turn == turn_anchor and (planner_steps - last_nudge_planner) < COOLDOWN_PLANNER_STEPS:
        return {}

    if state_path:
        state["last_nudge_turn"] = turn_anchor
        state["last_nudge_planner_steps"] = planner_steps
        _save_hook_state(state_path, state)

    if crossed_edit:
        detail = f"{t_stats['edit_calls']} file edits ({distinct_edits} files)"
    else:
        detail = f"{t_stats['explore_calls']} local read/command steps"

    if profile == "heavy":
        nudge_body = (
            f"[Ligong Agent-Usage Reminder · heavy] Detected {detail} on Brain without `ligong`. "
            "If this is high-noise exploration (large logs/DBs, wide cross-repo audit) or parallelizable work, "
            "isolate it via `ligong run --read-only` or `ligong batch` so Brain context stays lean; ignore for routine direct work."
        )
    elif profile == "eco":
        nudge_body = (
            f"[Ligong Agent-Usage Reminder · eco] Detected {detail} executed directly on Brain in `eco` mode. "
            "Hand off remaining exploration, coding, testing, or long-form doc authoring via `ligong run` / `ligong batch` "
            "(pin coordinates you already found and request a concise summary/diff instead of reading full files into Brain)."
        )
    else:
        nudge_body = (
            f"[Ligong Agent-Usage Reminder · balanced] Detected {detail} executed directly on Brain without `ligong`. "
            "If remaining work involves implementation, test/lint/CI fix loops, cross-repo auditing, "
            "or log/data analysis & report generation, hand off the rest via `ligong run` or `ligong batch` now "
            "(pin exact coordinates into `<spec>`; ignore if finishing a small inline tweak or interactive external op)."
        )

    return {
        "injectSteps": [{"systemMessage": {"systemMessage": nudge_body}}],
        "terminationBehavior": "",
    }


def dispatch_hook_payload(
    payload: dict[str, Any],
    *,
    home_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    event = str(payload.get("hookEventName") or "").strip()
    if event == "PreToolUse":
        return handle_pre_tool_use(payload, home_dir=home_dir, env=env)
    if event == "PreInvocation":
        return handle_pre_invocation(payload, home_dir=home_dir, env=env)
    return {}


def run_stdio_hook() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
        out = dispatch_hook_payload(payload)
    except Exception:  # noqa: BLE001 - lifecycle hook must fail open on any unexpected runtime error
        # Always fail open with valid empty JSON so we never disrupt host execution
        out = {}
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    sys.stdout.flush()
    return 0


def main() -> None:
    raise SystemExit(run_stdio_hook())


if __name__ == "__main__":
    main()
