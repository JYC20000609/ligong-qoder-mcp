"""固定的日志样本。评测前只把 app.log 放入任务目录。"""

from __future__ import annotations


def log_lines(rows: int) -> list[str]:
    lines = []
    for i in range(rows):
        service = ("parser", "storage", "gateway")[i % 3]
        event = "ERROR timeout" if i % 8 == 0 else "INFO completed"
        lines.append(f"12:{i // 60:02}:{i % 60:02} {service} {event} request={i:04d}")
    return lines


def expected(lines: list[str]) -> dict[str, list]:
    """按日志内容独立核验主模型和 Worker 的最终答案。"""
    totals = {}
    for line in lines:
        ts, service, level, *_ = line.split()
        if level == "ERROR":
            previous, last = totals.get(service, [0, ""])
            totals[service] = [previous + 1, max(last, ts)]
    return totals
