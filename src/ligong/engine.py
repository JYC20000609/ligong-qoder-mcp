from __future__ import annotations

import asyncio
import ctypes
import os
import signal
import sys
import time
from pathlib import Path

from .backends import get_backend
from .config import read_only_command
from .events import _ingest_stream_line
from .git_ops import run_simple_cmd
from .tasks import TaskRecord, _write_task_meta


async def _has_workspace_modifications(record: TaskRecord) -> bool:
    """Check whether a non-read-only git workspace already has uncommitted edits (e.g. via Bash)."""
    if record.read_only or not record.exec_cwd:
        return False
    try:
        rc, out, _ = await run_simple_cmd(
            ["git", "status", "--porcelain", "--untracked-files=normal"],
            cwd=record.exec_cwd,
            timeout=10.0,
        )
        if rc != 0:
            return False
        for line in out.splitlines():
            if len(line) < 4:
                continue
            rel = line[3:].split(" -> ", 1)[-1].strip()
            if rel and rel not in record.preexisting:
                return True
        return False
    except OSError:
        return False


def _make_child_preexec():
    def _preexec() -> None:
        os.setsid()
        if sys.platform.startswith("linux"):
            try:
                ctypes.CDLL("libc.so.6").prctl(1, int(signal.SIGTERM))
            except (OSError, AttributeError):
                pass

    return _preexec


def _signal_group(proc: asyncio.subprocess.Process, sig: int) -> bool:
    # Only this executor owns the fresh session. Its leader can exit before its children.
    if hasattr(os, "killpg"):
        try:
            os.killpg(proc.pid, sig)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            pass
    if proc.returncode is not None:
        return False
    if sig:
        proc.send_signal(sig)
    return True


async def _terminate_process_gracefully(
    proc: asyncio.subprocess.Process,
    *,
    grace_sigint_seconds: float = 5.0,
    grace_sigterm_seconds: float = 5.0,
) -> str:
    """Stop the owned group, including children that outlive the group leader."""
    last = "exited"
    for sig, grace, label in (
        (signal.SIGINT, grace_sigint_seconds, "sigint"),
        (signal.SIGTERM, grace_sigterm_seconds, "sigterm"),
        (signal.SIGKILL, 0, "sigkill"),
    ):
        if not _signal_group(proc, sig):
            break
        last = label
        deadline = time.monotonic() + grace
        while time.monotonic() < deadline:
            if proc.returncode is not None and not _signal_group(proc, 0):
                return last
            await asyncio.sleep(min(0.05, max(0, deadline - time.monotonic())))
    # asyncio's wait() may also wait on inherited pipes, so bound the drain time.
    try:
        await asyncio.wait_for(proc.wait(), timeout=2.0)
    except asyncio.TimeoutError:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    return last


_TAIL_LIMIT = 64 * 1024


async def _read_stream_events(stream: asyncio.StreamReader, record: TaskRecord) -> None:
    while raw := await stream.readline():
        _ingest_stream_line(record, raw.decode("utf-8", errors="replace"))


async def _read_all_stderr(stream: asyncio.StreamReader, record: TaskRecord) -> None:
    # Diagnostics can repeat indefinitely without any actual progress.
    tail = bytearray()
    truncated = False
    while chunk := await stream.read(16384):
        tail.extend(chunk)
        if len(tail) > _TAIL_LIMIT:
            del tail[:-_TAIL_LIMIT]
            truncated = True
    prefix = "[stderr truncated]\n" if truncated else ""
    record.stderr = prefix + tail.decode("utf-8", errors="replace").strip()


async def _drain(stream: asyncio.StreamReader) -> None:
    while await stream.read(65536):
        pass


async def run_process(
    record: TaskRecord,
    *,
    permission_mode: str,
    resume_session_id: str | None,
    append_system_prompt: str | None,
    strict_mcp_config: bool,
    grace_sigint_seconds: float,
    grace_sigterm_seconds: float,
) -> str:
    stop = Path(record.job_dir, "stop.request") if record.job_dir else None
    if stop and stop.exists():
        raise asyncio.CancelledError
    idle, ceiling = record.idle_timeout_seconds, record.max_runtime_seconds
    max_turns, no_edit_turns = int(record.max_turns), int(record.no_edit_turns)
    if idle < 0 or ceiling < 0 or max_turns < 0 or no_edit_turns < 0:
        raise ValueError("Timeout and turn limit values must be non-negative")
    start = record.last_event_at = time.monotonic()
    record.last_event_ts = time.time()
    workspace_dirty_verified = False

    if record.read_only:
        output = (
            f"Write any requested report only to {record.output_dir} ($LIGONG_OUTPUT_DIR)."
            if record.output_dir
            else "Return the report in your final answer."
        )
        append_system_prompt = (
            f"{append_system_prompt or ''}\nReview only. Project files are read-only. "
            f"Temporary files are discarded. {output}"
        ).strip()
    backend = get_backend(record.backend)
    worker_name = "qodercli" if record.backend == "qoder" else record.backend
    build_kwargs = {
        "model": record.model,
        "reasoning_effort": record.reasoning_effort,
        "permission_mode": permission_mode,
        "resume_session_id": resume_session_id,
        "append_system_prompt": append_system_prompt,
        "strict_mcp_config": strict_mcp_config,
        "read_only": record.read_only,
    }
    build_async = getattr(backend, "build_command_async", None)
    if callable(build_async):
        if ceiling > 0:
            build_kwargs["probe_timeout"] = min(3.0, ceiling)
            build_kwargs["deadline"] = start + ceiling
        cmd = await build_async(record.prompt, record.exec_cwd, **build_kwargs)
    else:
        cmd = await asyncio.to_thread(
            backend.build_command, record.prompt, record.exec_cwd, **build_kwargs
        )
    if record.read_only:
        backend_binds = await asyncio.to_thread(
            backend.readonly_home_binds, Path("/dev/shm/ligong-home")
        )
        cmd = await asyncio.to_thread(
            read_only_command,
            cmd,
            cwd=record.exec_cwd,
            output_dir=record.output_dir,
            backend_binds=backend_binds,
        )
    if stop and stop.exists():
        raise asyncio.CancelledError
    if ceiling > 0 and (time.monotonic() - start) >= ceiling:
        record.timeout_reason = "max_runtime"
        record.error = (
            f"{worker_name} exceeded max_runtime ({ceiling:.0f}s) before starting "
            f"(last: {record.last_activity})"
        )
        return "timeout"
    worker_env = os.environ.copy()
    try:
        depth = int(worker_env.get("LIGONG_NESTING_DEPTH", "0"))
    except ValueError:
        depth = 0
    worker_env["LIGONG_WORKER"] = "1"
    worker_env["LIGONG_WORKER_BACKEND"] = record.backend
    worker_env["LIGONG_NESTING_DEPTH"] = str(depth + 1)
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=record.exec_cwd,
        env=worker_env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        limit=10 * 1024 * 1024,
        **(
            {"preexec_fn": _make_child_preexec()}
            if os.name == "posix"
            else {"start_new_session": True}
        ),
    )
    record._proc = proc
    _write_task_meta(record)
    assert proc.stdout is not None and proc.stderr is not None
    stdout = asyncio.create_task(_read_stream_events(proc.stdout, record))
    stderr = asyncio.create_task(_read_all_stderr(proc.stderr, record))
    waiter = asyncio.create_task(proc.wait())
    pending = {stdout, stderr, waiter}
    try:
        while pending:
            now = time.monotonic()
            if stop and stop.exists():
                raise asyncio.CancelledError
            if max_turns > 0 and record.turns_completed >= max_turns:
                record.timeout_reason = "max_turns"
                record.error = (
                    f"{worker_name} reached max_turns safety cap ({max_turns} turns) "
                    f"without finishing ({record.last_activity})"
                )
                return "timeout"
            if (
                not record.read_only
                and no_edit_turns > 0
                and record.turns_completed >= no_edit_turns
                and record.write_tool_calls == 0
                and not workspace_dirty_verified
            ):
                if await _has_workspace_modifications(record):
                    workspace_dirty_verified = True
                else:
                    record.timeout_reason = "no_edit_spin"
                    record.error = (
                        f"{worker_name} spun for {record.turns_completed} turns with zero file edits "
                        f"(no_edit_turns={no_edit_turns}, last: {record.last_activity}); "
                        "escalate to Brain to split tasks or resolve ambiguity."
                    )
                    return "timeout"
            delay = 0.5
            for limit, since, reason in (
                (idle, record.last_event_at, "idle_timeout"),
                (ceiling, start, "max_runtime"),
            ):
                if limit > 0:
                    remaining = limit - (now - since)
                    if remaining <= 0:
                        record.timeout_reason = reason
                        record.error = f"{worker_name} {reason} after {limit:g}s ({record.last_activity})"
                        return "timeout"
                    delay = min(delay, remaining)
            done, pending = await asyncio.wait(
                pending, timeout=delay, return_when=asyncio.FIRST_COMPLETED
            )
            for finished in done:
                finished.result()  # Surface a reader exception before waiting for process exit.

        if proc.returncode or record.error:
            if not record.error:
                diag_parts: list[str] = []
                if record.stderr:
                    stderr_lines = [ln.strip() for ln in record.stderr.splitlines() if ln.strip()]
                    if stderr_lines:
                        diag_parts.append(" | ".join(stderr_lines[-3:])[:400])
                if not diag_parts and record.raw_stdout_tail:
                    diag_parts.append(" | ".join(record.raw_stdout_tail[-3:])[:400])
                suffix = f": {diag_parts[0]}" if diag_parts else ""
                record.error = f"{worker_name} exited with code {proc.returncode}{suffix}"
            return "failed"
        if record.result is None:
            detail = ""
            if record.raw_stdout_tail:
                detail = f": {' | '.join(record.raw_stdout_tail[-2:])[:300]}"
            elif record.stderr:
                stderr_lines = [ln.strip() for ln in record.stderr.splitlines() if ln.strip()]
                if stderr_lines:
                    detail = f": {' | '.join(stderr_lines[-2:])[:300]}"
            record.error = f"{worker_name} exited without a valid final result event{detail}"
            return "failed"
        return "completed"
    finally:
        if pending or proc.returncode is None:
            # A failed readline (e.g. overlong line) must not leave a paused pipe blocking wait().
            drains = [
                asyncio.create_task(_drain(pipe))
                for reader, pipe in ((stdout, proc.stdout), (stderr, proc.stderr))
                if reader.done() and not pipe.at_eof()
            ]
            record.termination_method = await _terminate_process_gracefully(
                proc,
                grace_sigint_seconds=grace_sigint_seconds,
                grace_sigterm_seconds=grace_sigterm_seconds,
            )
            readers = [stdout, stderr, waiter, *drains]
            _, unfinished = await asyncio.wait(readers, timeout=1.0)
            for task in unfinished:
                task.cancel()
            await asyncio.gather(*readers, return_exceptions=True)
        record.exit_code = proc.returncode
        record._proc = None
