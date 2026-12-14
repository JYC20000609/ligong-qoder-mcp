# /// script
# requires-python = ">=3.10"
# dependencies = ["tiktoken==0.12.0"]
# ///
"""可重复的主模型可见文本对照。只做本地分词，不启动 Worker 或调用模型。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import tiktoken

if __package__:
    from .log_case import expected, log_lines
else:
    from log_case import expected, log_lines

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ligong.tasks import TaskRecord


def sample(rows: int) -> dict[str, tuple[str, ...]]:
    """三种路径使用相同的问题、原始日志和最终答案。"""
    question = "检查 /demo/app.log，按服务统计 ERROR 的次数，列出最后一次发生的时间。"
    lines = log_lines(rows)
    errors = [line for line in lines if " ERROR " in line]
    summary = expected(lines)
    answer = "，".join(f"{name} {n} 次，最后一次 {ts}" for name, (n, ts) in summary.items()) + "。"
    spec = "读取 app.log，按服务统计 ERROR 的次数和最后一次时间。只返回统计结果。"
    folder = "/home/demo/.cache/ligong/runs/q-12345678"
    task = TaskRecord(
        task_id="q-12345678",
        prompt=spec,
        repo_dir="/demo",
        exec_cwd="/demo",
        read_only=True,
        model="Qwen4-Max",
        reasoning_effort="max",
        started_at=0,
        finished_at=12.5,
        turns_completed=3,
        last_activity="finished (success)",
        session_id="11111111-2222-3333-4444-555555555555",
        status="completed",
        exit_code=0,
        job_dir=folder,
        progress_file=folder + "/progress.md",
        result_file=folder + "/result.json",
        result=answer,
    )
    # 保留完整 JSON 返回的成本，静音模式不返回中间进度。
    payload = json.dumps(task.to_full_dict(), ensure_ascii=False, indent=2) + "\n"
    return {
        "full": (question, "cat /demo/app.log", "\n".join(lines) + "\n", answer),
        "filtered": (question, "grep ' ERROR ' /demo/app.log", "\n".join(errors) + "\n", answer),
        "delegated": (question, f"ligong run --cwd /demo --read-only -q '{spec}'", payload, answer),
    }


def main() -> None:
    encoding = tiktoken.get_encoding("o200k_base")
    print("行数 | 全文 | grep | 委派 | 相比全文节省 | 节省率")
    for rows in (10, 100, 500):
        counts = {
            key: sum(len(encoding.encode_ordinary(part)) for part in parts)
            for key, parts in sample(rows).items()
        }
        delta = counts["full"] - counts["delegated"]
        print(
            f"{rows} | {counts['full']} | {counts['filtered']} | {counts['delegated']} "
            f"| {delta:+d} | {delta / counts['full']:+.1%}"
        )


if __name__ == "__main__":
    main()
