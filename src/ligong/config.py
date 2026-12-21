from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

DEFAULT_MODEL_FALLBACK = "Qwen4-Max"
DEFAULT_REASONING_EFFORT_FALLBACK = "max"
DEFAULT_IDLE_TIMEOUT_SECONDS = 300
DEFAULT_MAX_RUNTIME_SECONDS = 3600
DEFAULT_EFFICIENCY_PROMPT = (
    "Work efficiently and stay strictly within the requested scope. "
    "Batch file reads in parallel, start editing or writing deliverables early once you have enough context, "
    "and avoid redundant exploration or unrelated edits. "
    "For analysis, review, or report tasks that write to an output file, persist incremental findings early "
    "instead of holding everything until the final turn. "
    "Never run recursive grep or full-directory scans over directories containing large binary, database, "
    "or archive files—always target specific text/source files explicitly. "
    "Do NOT run heavy multi-minute native/source builds or large network downloads "
    "unless explicitly requested—run only fast targeted syntax/unit checks and return a concise, structured final response."
)

VALID_PERMISSION_MODES = {
    "default",
    "accept_edits",
    "bypass_permissions",
    "dont_ask",
    "auto",
}


def _resolve_qoder_bin() -> str:
    env_bin = os.environ.get("QODERCLI_BIN")
    if env_bin:
        return env_bin
    found = shutil.which("qodercli")
    if found:
        return found
    local_bin = Path.home() / ".local" / "bin" / "qodercli"
    if local_bin.exists():
        return str(local_bin)
    return "qodercli"


def get_state_file_path(
    home_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> Path:
    env_map = env if env is not None else os.environ
    explicit = env_map.get("LIGONG_STATE_FILE", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    home = Path(home_dir).expanduser() if home_dir is not None else Path.home()
    xdg = env_map.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else home / ".config"
    return base / "ligong" / "state.json"


def read_persisted_preferences(
    home_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Read user-persisted defaults (`default_backend`, `default_model`, `default_reasoning_effort`, ...)."""
    path = get_state_file_path(home_dir=home_dir, env=env)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _resolve_model(model: str | None) -> str | None:
    if model and model.strip():
        return model.strip()
    env_model = os.environ.get("QODER_DEFAULT_MODEL")
    if env_model is not None:
        return env_model.strip() or None
    saved = read_persisted_preferences().get("default_model")
    if isinstance(saved, str) and saved.strip():
        return saved.strip()
    return DEFAULT_MODEL_FALLBACK


def _resolve_reasoning_effort(reasoning_effort: str | None) -> str | None:
    if reasoning_effort and reasoning_effort.strip():
        return reasoning_effort.strip()
    env_effort = os.environ.get("QODER_DEFAULT_REASONING_EFFORT")
    if env_effort is not None:
        return env_effort.strip() or None
    saved = read_persisted_preferences().get("default_reasoning_effort")
    if saved is not None and isinstance(saved, str):
        val = saved.strip()
        if val.lower() in ("none", "off", "default", ""):
            return None
        return val
    return DEFAULT_REASONING_EFFORT_FALLBACK


def _resolve_int_setting(value: float | None, env_var: str, fallback: int) -> int:
    if value is not None:
        if value < 0:
            raise ValueError(f"{env_var} must be non-negative")
        return int(value)
    raw = os.environ.get(env_var, "").strip()
    if raw:
        try:
            if int(raw) >= 0:
                return int(raw)
        except ValueError:
            pass
    return fallback


def _resolve_idle_timeout(idle_timeout_seconds: float | None) -> int:
    return _resolve_int_setting(
        idle_timeout_seconds, "LIGONG_IDLE_TIMEOUT", DEFAULT_IDLE_TIMEOUT_SECONDS
    )


def _resolve_max_runtime(timeout_seconds: float | None) -> int:
    return _resolve_int_setting(timeout_seconds, "LIGONG_MAX_RUNTIME", DEFAULT_MAX_RUNTIME_SECONDS)


def _build_qoder_command(
    prompt: str,
    exec_cwd: str,
    *,
    model: str | None = None,
    reasoning_effort: str | None = None,
    permission_mode: str = "bypass_permissions",
    resume_session_id: str | None = None,
    append_system_prompt: str | None = None,
    strict_mcp_config: bool = True,
    output_format: str = "stream-json",
) -> list[str]:
    if permission_mode not in VALID_PERMISSION_MODES:
        raise ValueError(
            f"Invalid permission_mode '{permission_mode}'. "
            f"Must be one of: {', '.join(sorted(VALID_PERMISSION_MODES))}"
        )

    cmd = [
        _resolve_qoder_bin(),
        "-p",
        "-o",
        output_format,
        "-w",
        exec_cwd,
        "--permission-mode",
        permission_mode,
    ]
    if strict_mcp_config:
        cmd.append("--strict-mcp-config")
    if model:
        cmd.extend(["-m", model])
    if reasoning_effort:
        cmd.extend(["--reasoning-effort", reasoning_effort])
    if resume_session_id:
        cmd.extend(["-r", resume_session_id])

    combined_sys = DEFAULT_EFFICIENCY_PROMPT
    if append_system_prompt and append_system_prompt.strip():
        combined_sys = f"{DEFAULT_EFFICIENCY_PROMPT}\n\n{append_system_prompt.strip()}"
    cmd.extend(["--append-system-prompt", combined_sys])

    cmd.extend(["--", prompt])
    return cmd


def trace_enabled() -> bool:
    return os.environ.get("LIGONG_TRACE", "1").strip().lower() not in ("0", "no", "false")


def check_recursion_guard() -> None:
    """Prevent accidental nested Ligong worker recursion unless explicitly opted in."""
    if os.environ.get("LIGONG_WORKER") == "1" and os.environ.get("LIGONG_ALLOW_NESTED") != "1":
        parent = os.environ.get("LIGONG_WORKER_BACKEND", "worker")
        raise RuntimeError(
            f"Refusing nested ligong invocation inside an active Ligong {parent} worker "
            "(set LIGONG_ALLOW_NESTED=1 to override)."
        )


def read_only_command(
    cmd: list[str],
    *,
    cwd: str | None = None,
    output_dir: str | None = None,
    backend_binds: list[str] | None = None,
) -> list[str]:
    """Give the worker a private home and /tmp. Only a dedicated report directory persists."""
    bwrap = shutil.which("bwrap")
    if not bwrap:
        raise RuntimeError("--read-only requires bubblewrap (bwrap). Refusing an unprotected run.")
    work = Path(cwd or os.getcwd()).resolve()
    root = next((d for d in (work, *work.parents) if (d / ".git").exists()), work)
    private = Path("/dev/shm/ligong-home")
    tmp = Path("/tmp")
    if root == tmp or root.is_relative_to("/dev/shm"):
        raise ValueError("Choose a specific project directory outside the private runtime mounts")
    args = [
        bwrap,
        "--die-with-parent",
        "--unshare-pid",
        "--new-session",
        "--ro-bind",
        "/",
        "/",
        "--dev",
        "/dev",
        "--proc",
        "/proc",
        "--tmpfs",
        "/dev/shm",
        "--tmpfs",
        "/tmp",
        "--perms",
        "0700",
        "--dir",
        str(private),
        "--dir",
        str(private / ".config"),
        "--dir",
        str(private / ".cache"),
        "--dir",
        str(private / ".local/share"),
        "--dir",
        str(private / ".local/state"),
        "--dir",
        str(private / "runtime"),
        "--setenv",
        "HOME",
        str(private),
        "--setenv",
        "XDG_CONFIG_HOME",
        str(private / ".config"),
        "--setenv",
        "XDG_CACHE_HOME",
        str(private / ".cache"),
        "--setenv",
        "XDG_DATA_HOME",
        str(private / ".local/share"),
        "--setenv",
        "XDG_STATE_HOME",
        str(private / ".local/state"),
        "--setenv",
        "XDG_RUNTIME_DIR",
        str(private / "runtime"),
        "--setenv",
        "TMPDIR",
        "/tmp",
        "--setenv",
        "TMP",
        "/tmp",
        "--setenv",
        "TEMP",
        "/tmp",
        "--setenv",
        "GIT_OPTIONAL_LOCKS",
        "0",
        "--unsetenv",
        "LIGONG_OUTPUT_DIR",
    ]
    # Re-expose inputs hidden by the private /tmp, including a test/venv executable.
    executable = Path(shutil.which(cmd[0]) or cmd[0]).absolute()
    inputs = [root, Path(sys.prefix), executable]
    if (root / ".git").is_file():
        gitdir = (root / ".git").read_text().removeprefix("gitdir: ").strip()
        admin = (root / gitdir).resolve()
        common = admin / "commondir"
        if common.is_file():
            inputs.append((admin / common.read_text().strip()).resolve())
        else:
            inputs.append(admin)
    for source in inputs:
        if source != tmp and source.is_relative_to(tmp) and source.exists():
            args += ["--ro-bind", str(source), str(source)]
    if backend_binds is None:
        from .backends.qoder import QoderBackend

        backend_binds = QoderBackend().readonly_home_binds(private)
    args += backend_binds
    if output_dir:
        output = Path(output_dir).expanduser().resolve()
        if (
            output.is_relative_to(root)
            or root.is_relative_to(output)
            or output.is_relative_to("/dev/shm")
            or output.is_relative_to(Path.home() / ".qoder")
            or output.is_relative_to(Path.home() / ".codex")
        ):
            raise ValueError(
                "--output-dir must be a dedicated directory outside the project and runtime"
            )
        output.mkdir(mode=0o700, parents=True, exist_ok=True)
        if any(output.iterdir()):
            raise ValueError("--output-dir must be empty")
        args += ["--bind", str(output), str(output), "--setenv", "LIGONG_OUTPUT_DIR", str(output)]
    return [*args, "--chdir", str(work), "--", *cmd]
