"""Last-resort stop for an authenticated, detached Ligong worker on Linux."""

from __future__ import annotations

import os
import select
import signal
import sys
import time
from contextlib import ExitStack
from pathlib import Path


def _stat(pid: int) -> list[str]:
    # comm can contain spaces and parentheses. Fields after it start at state (3).
    return Path(f"/proc/{pid}/stat").read_bytes().rsplit(b") ", 1)[1].decode().split()


def process_token(pid: int) -> str | None:
    try:
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        return f"{boot}:{_stat(pid)[19]}"
    except (OSError, IndexError):
        return None


def _pidfd_call(number: int, *args: int) -> int:
    # Some portable Python builds omit the pidfd wrappers even on modern Linux.
    if sys.platform != "linux" or os.uname().machine not in {"x86_64", "aarch64"}:
        raise RuntimeError("This platform does not provide pidfd support")
    import ctypes

    syscall = ctypes.CDLL(None, use_errno=True).syscall
    syscall.restype = ctypes.c_long
    result = syscall(number, *args)
    if result == -1:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))
    return result


def _open_pid(pid: int, stack: ExitStack) -> int:
    fd = os.pidfd_open(pid) if hasattr(os, "pidfd_open") else _pidfd_call(434, pid, 0)
    stack.callback(os.close, fd)
    return fd


def _signal(fd: int, sig: int) -> None:
    if hasattr(signal, "pidfd_send_signal"):
        signal.pidfd_send_signal(fd, sig)
    else:
        _pidfd_call(424, fd, sig, 0, 0)


def _exited(fd: int, seconds: float = 0) -> bool:
    poll = select.poll()
    poll.register(fd, select.POLLIN)
    return bool(poll.poll(int(seconds * 1000)))


def _freeze(pid: int, fd: int, stack: ExitStack) -> None:
    if _stat(pid)[0] in ("T", "t"):
        return
    _signal(fd, signal.SIGSTOP)

    def resume_if_alive() -> None:
        try:
            if not _exited(fd):
                _signal(fd, signal.SIGCONT)
        except ProcessLookupError:
            pass

    stack.callback(resume_if_alive)
    deadline = time.monotonic() + 1
    while _stat(pid)[0] not in ("T", "t", "Z"):
        if time.monotonic() >= deadline:
            raise RuntimeError("Worker did not pause for a safe shutdown")
        time.sleep(0.01)


def _children(pid: int, stack: ExitStack) -> list[int]:
    """Pin verified descendants, including the worker's separate Qoder session."""
    fds = []
    for path in Path(f"/proc/{pid}/task").glob("*/children"):
        try:
            children = path.read_text().split()
        except FileNotFoundError:
            continue
        for value in children:
            child = int(value)
            try:
                fd = _open_pid(child, stack)
                state = _stat(child)
                if state[0] == "Z" or int(state[1]) != pid or _exited(fd):
                    continue
                _freeze(child, fd, stack)
                fds.extend(_children(child, stack))
                fds.append(fd)
            except (ProcessLookupError, FileNotFoundError):
                continue
    return fds


def force_stop_worker(pid: int, token: str | None, job_dir: Path) -> bool:
    """Return False if the worker finished normally before escalation."""
    if not token or pid <= 1 or pid == os.getpid():
        raise ValueError("Missing or invalid detached worker identity")
    with ExitStack() as stack:
        fd = _open_pid(pid, stack)
        if _exited(fd):
            return False
        proc = Path(f"/proc/{pid}")
        argv = (proc / "cmdline").read_bytes().rstrip(b"\0").split(b"\0")
        expected = [b"-m", b"ligong.cli", b"_worker", b"--job-dir", os.fsencode(job_dir.resolve())]
        if (
            proc.stat().st_uid != os.getuid()
            or process_token(pid) != token
            or os.getsid(pid) != pid
            or argv[1:] != expected
        ):
            raise ValueError("Refusing to signal an unverified detached worker")
        _freeze(pid, fd, stack)
        if (job_dir / "result.json").exists() or _exited(fd):
            return False
        targets = [*_children(pid, stack), fd]
        for target in targets:
            if not _exited(target):
                _signal(target, signal.SIGKILL)
        if not all(_exited(target, 2) for target in targets):
            raise RuntimeError("Forced stop requested but termination was not confirmed")
        return True
