from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from .config import trace_enabled
from .jobs import append_progress_entry
from .tasks import TaskRecord, _emit_task_event, _write_task_meta

_WRITE_TOOL_NAMES = frozenset(
    {
        "edit",
        "write",
        "multiedit",
        "apply_patch",
        "notebookedit",
        "create_file",
        "edit_file",
        "write_file",
        "replace_file_content",
        "multi_replace_file_content",
    }
)


def _is_write_tool_label(label: str) -> bool:
    name = label.split("(", 1)[0].strip().lower()
    return name in _WRITE_TOOL_NAMES


def _extract_session_id(obj: Any) -> str | None:
    if isinstance(obj, dict):
        for key in ("session_id", "sessionId", "conversation_id", "conversationId"):
            val = obj.get(key)
            if isinstance(val, str) and val:
                return val
    return None


def _parse_assistant_event(
    obj: dict[str, Any],
) -> tuple[str | None, str | None, str | None, list[str]]:
    """Return (activity_label, text_content, thinking_content, tool_labels) from an assistant event."""
    msg = obj.get("message")
    if not isinstance(msg, dict):
        return None, None, None, []

    tools: list[str] = []
    texts: list[str] = []
    thinkings: list[str] = []

    for key in ("reasoning_content", "thinking", "reasoning"):
        top_think = msg.get(key)
        if isinstance(top_think, str) and top_think.strip():
            thinkings.append(top_think.strip())

    content = msg.get("content")
    if isinstance(content, list):
        for block in content:
            if not isinstance(block, dict):
                continue
            btype = block.get("type")
            if btype == "tool_use":
                name = block.get("name", "tool")
                inp = block.get("input")
                detail = ""
                if isinstance(inp, dict):
                    for key in ("file_path", "path", "command", "pattern"):
                        v = inp.get(key)
                        if isinstance(v, str) and v:
                            detail = v[:60]
                            break
                tools.append(f"{name}({detail})" if detail else str(name))
            elif btype in ("thinking", "reasoning", "thought"):
                t = block.get("thinking") or block.get("text") or block.get("reasoning")
                if isinstance(t, str) and t.strip():
                    thinkings.append(t.strip())
            elif btype == "text":
                t = block.get("text")
                if isinstance(t, str) and t.strip():
                    texts.append(t.strip())

    activity = None
    if tools:
        activity = "tool:" + ", ".join(tools[:3])
    elif texts:
        snippet = texts[-1].replace("\n", " ")[:100]
        activity = f"text:{snippet}"
    elif thinkings:
        snippet = thinkings[-1].replace("\n", " ")[:100]
        activity = f"thinking:{snippet}"

    full_text = "\n".join(texts) if texts else None
    full_thinking = "\n".join(thinkings) if thinkings else None
    return activity, full_text, full_thinking, tools


def _summarize_assistant_event(obj: dict[str, Any]) -> tuple[str | None, str | None]:
    """Return (activity_label, text_content) from a stream-json assistant event."""
    activity, full_text, _, _ = _parse_assistant_event(obj)
    return activity, full_text


def _ingest_qoder_event(record: TaskRecord, obj: dict[str, Any]) -> bool:
    if obj.get("type") not in {
        "assistant",
        "result",
        "user",
        "system",
        "stream_event",
        "tool_result",
    }:
        return False
    record.last_event_at = time.monotonic()
    record.last_event_ts = time.time()

    sid = _extract_session_id(obj)
    if sid and not record.session_id:
        record.session_id = sid

    etype = obj.get("type")

    if etype in ("assistant", "result"):
        usage = obj.get("usage")
        if isinstance(usage, dict):
            ratio = usage.get("context_usage_ratio")
            if ratio:
                try:
                    record.context_usage_ratio = max(record.context_usage_ratio, float(ratio))
                except (TypeError, ValueError):
                    pass

    if etype == "system":
        subtype = obj.get("subtype")
        if subtype == "init":
            record.last_activity = "initialized"
            _write_task_meta(record)
    elif etype == "user":
        # tool_result events come back as user messages in stream-json
        record.in_tool_call = False
        _write_task_meta(record)
    elif etype == "assistant":
        record.turns_completed += 1
        activity, text, thinking, tools = _parse_assistant_event(obj)
        has_tools = bool(tools)
        if has_tools:
            record.tool_calls_completed += len(tools)
            record.write_tool_calls += sum(1 for t in tools if _is_write_tool_label(t))
        if not trace_enabled():
            activity = "tool call" if has_tools else "assistant"
            tools, thinking, text = [], None, None
        record.in_tool_call = has_tools
        if activity:
            record.last_activity = f"turn {record.turns_completed}: {activity}"
            if has_tools:
                record.tool_trace.append(record.last_activity)
                if len(record.tool_trace) > 100:
                    record.tool_trace = record.tool_trace[-100:]
        if text:
            record.last_assistant_text = text
            record.progress_notes.append(text[-6000:])
            if len(record.progress_notes) > 40:
                record.progress_notes = record.progress_notes[-40:]
        if record.progress_file:
            try:
                append_progress_entry(
                    Path(record.progress_file),
                    turn=record.turns_completed,
                    activity=activity or "assistant",
                    text=text,
                    thinking=thinking,
                )
            except OSError:
                pass
        _emit_task_event(
            record,
            {
                "kind": "turn",
                "turn": record.turns_completed,
                "activity": activity or "assistant",
                "thinking": thinking,
                "text": text,
                "tools": tools,
            },
        )
        _write_task_meta(record)
    elif etype == "result":
        record.in_tool_call = False
        if isinstance(obj.get("num_turns"), int):
            # When qodercli spawns internal parallel subagents (`Agent`), each subagent
            # completion emits an intermediate `result` with a small `num_turns` (e.g. 1..3),
            # and the final outer `result` only counts outer coordinator turns. Never shrink
            # `turns_completed` below already-observed assistant/tool steps.
            record.turns_completed = max(record.turns_completed, obj["num_turns"])
        res_text = obj.get("result")
        if (
            isinstance(res_text, str)
            and res_text.strip()
            or isinstance(res_text, (dict, list))
            and res_text
        ):
            record.result = res_text
        else:
            record.error = "qodercli emitted an empty or invalid result event"
        record.last_activity = f"finished ({obj.get('subtype', 'done')})"
        if (
            obj.get("is_error") or str(obj.get("subtype", "")).startswith("error")
        ) and not record.error:
            record.error = str(res_text or "qodercli reported error")

        duration_api_ms = obj.get("duration_api_ms")
        if isinstance(duration_api_ms, (int, float)):
            record.duration_api_ms = int(duration_api_ms)
        usage = obj.get("usage")
        if isinstance(usage, dict):
            for key, attr in (
                ("input_tokens", "reported_input_tokens"),
                ("output_tokens", "reported_output_tokens"),
            ):
                val = usage.get(key)
                if isinstance(val, (int, float)):
                    setattr(record, attr, int(val))
        _write_task_meta(record)
    return True


def _ingest_stream_line(record: TaskRecord, line: str) -> None:
    line = line.strip()
    if not line:
        return

    try:
        obj = json.loads(line)
    except json.JSONDecodeError:
        return

    if not isinstance(obj, dict):
        return

    from .backends import get_backend

    get_backend(record.backend).ingest_event(record, obj)


def _parse_qoder_output(raw_stdout: str) -> tuple[Any, str | None]:
    text = raw_stdout.strip()
    if not text:
        return "", None

    # 1) Single JSON object
    try:
        parsed = json.loads(text)
        session_id = _extract_session_id(parsed)
        return parsed, session_id
    except json.JSONDecodeError:
        pass

    # 2) NDJSON / stream-json lines
    events: list[Any] = []
    session_id: str | None = None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            events.append(obj)
            if not session_id:
                session_id = _extract_session_id(obj)
        except json.JSONDecodeError:
            continue

    if events:
        last = events[-1]
        if isinstance(last, dict) and any(
            k in last for k in ("result", "content", "message", "output", "text")
        ):
            return last, session_id
        return events, session_id

    # 3) Plain text fallback
    return text, None
