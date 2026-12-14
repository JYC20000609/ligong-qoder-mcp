from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from ..tasks import TaskRecord

DEFAULT_BACKEND_FALLBACK = "qoder"
SUPPORTED_BACKENDS = ("qoder", "codex")


class WorkerBackend(Protocol):
    """Adapter interface for pluggable CLI coding workers (qoder, codex, ...)."""

    name: str

    def resolve_bin(self) -> str: ...

    def resolve_model(self, model: str | None) -> str | None: ...

    def resolve_reasoning_effort(self, effort: str | None) -> str | None: ...

    def build_command(
        self,
        prompt: str,
        exec_cwd: str,
        *,
        model: str | None = None,
        reasoning_effort: str | None = None,
        permission_mode: str = "bypass_permissions",
        resume_session_id: str | None = None,
        append_system_prompt: str | None = None,
        strict_mcp_config: bool = True,
        read_only: bool = False,
    ) -> list[str]: ...

    def readonly_home_binds(self, private_home: Path) -> list[str]: ...

    def ingest_event(self, record: TaskRecord, obj: dict[str, Any]) -> bool: ...


def resolve_backend_name(backend: str | None = None) -> str:
    if backend is not None:
        if not isinstance(backend, str):
            raise ValueError(
                f"Unsupported backend {backend!r}; expected one of {', '.join(SUPPORTED_BACKENDS)}"
            )
        if backend.strip():
            name = backend.strip().lower()
        else:
            env_backend = os.environ.get("LIGONG_DEFAULT_BACKEND", "").strip().lower()
            name = env_backend or DEFAULT_BACKEND_FALLBACK
    else:
        env_backend = os.environ.get("LIGONG_DEFAULT_BACKEND", "").strip().lower()
        name = env_backend or DEFAULT_BACKEND_FALLBACK
    if name not in SUPPORTED_BACKENDS:
        raise ValueError(
            f"Unsupported backend {name!r}; expected one of {', '.join(SUPPORTED_BACKENDS)}"
        )
    return name


def get_backend(backend: str | None = None) -> WorkerBackend:
    name = resolve_backend_name(backend)
    if name == "qoder":
        from .qoder import QoderBackend

        return QoderBackend()
    if name == "codex":
        from .codex import CodexBackend

        return CodexBackend()
    raise ValueError(f"Unsupported backend {name!r}")
