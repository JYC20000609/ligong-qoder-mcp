from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..config import (
    _build_qoder_command,
    _resolve_model,
    _resolve_qoder_bin,
    _resolve_reasoning_effort,
)
from ..events import _ingest_qoder_event

if TYPE_CHECKING:
    from ..tasks import TaskRecord

_QODER_RO_FILES = (
    ".auth",
    ".config.json",
    "settings.json",
    "installation_id",
    "enterprise",
    "state.json",
    "umid-cache.json",
    ".models",
    "bin",
    "security-resources",
)


class QoderBackend:
    """Backend adapter for local `qodercli -p -o stream-json`."""

    name = "qoder"

    def resolve_bin(self) -> str:
        return _resolve_qoder_bin()

    def resolve_model(self, model: str | None) -> str | None:
        return _resolve_model(model)

    def resolve_reasoning_effort(self, effort: str | None) -> str | None:
        return _resolve_reasoning_effort(effort)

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
    ) -> list[str]:
        return _build_qoder_command(
            prompt,
            exec_cwd,
            model=model,
            reasoning_effort=reasoning_effort,
            permission_mode=permission_mode,
            resume_session_id=resume_session_id,
            append_system_prompt=append_system_prompt,
            strict_mcp_config=strict_mcp_config,
            read_only=read_only,
            output_format="stream-json",
        )

    def readonly_home_binds(self, private_home: Path) -> list[str]:
        args: list[str] = ["--dir", str(private_home / ".qoder")]
        home_qoder = Path.home() / ".qoder"
        for name in _QODER_RO_FILES:
            source = home_qoder / name
            if source.exists():
                args += ["--ro-bind", str(source), str(private_home / ".qoder" / name)]
        return args

    def ingest_event(self, record: TaskRecord, obj: dict[str, Any]) -> bool:
        return _ingest_qoder_event(record, obj)
