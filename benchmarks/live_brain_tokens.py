"""真实 Codex CLI 三路对照。仅 --live 会启动模型，默认只读取已保存的测量结果。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

if __package__:
    from .log_case import expected, log_lines
else:
    from log_case import expected, log_lines

ROOT = Path(__file__).resolve().parents[1]
SIZES = (10, 100, 500)
ROUTES = ("full", "grep", "delegated")
SPEC = '读取 app.log，按服务统计 ERROR 的次数和最后一次时间。只返回 JSON 对象，键为出现 ERROR 的服务名，值为 [次数,"HH:MM:SS"]。'
COMMANDS = {
    "full": "cat app.log",
    "grep": "grep ' ERROR ' app.log",
    "delegated": f"ligong run --cwd . --read-only -q '{SPEC}'",
}


def prompt(route: str) -> str:
    return (
        f"{SPEC}\n这是实测。请仅使用终端原样执行下方指定命令一次，等待命令结束。"
        f"基于真实返回内容给出答案。不要执行任何额外命令，禁止猜测或写文件。失败则返回 ERROR。\n{COMMANDS[route]}"
    )


def read_json(text: str):
    try:
        return json.loads(text.strip())
    except (ValueError, AttributeError):
        return None


def worker_content(text):
    """区分数值错误与内容正确但被 Markdown 围栏包裹的 JSON。"""
    if isinstance(text, str):
        block = re.fullmatch(
            r"```(?:json)?\s*(.*?)\s*```", text.strip(), flags=re.DOTALL | re.IGNORECASE
        )
        return read_json(block[1] if block else text)
    return text


def command_matches(actual: str, route: str) -> bool:
    try:
        argv = shlex.split(actual)
        if len(argv) == 3 and argv[1] in ("-lc", "-c"):
            argv = shlex.split(argv[-1])
        return argv == shlex.split(COMMANDS[route])
    except ValueError:
        return False


_EMPTY_STR_DROP_KEYS = frozenset({"stderr", "git_status", "git_diff_stat", "git_diff"})
_ZERO_NOISE_DROP_KEYS = frozenset({"idle_seconds", "preexisting_files_excluded"})
_USAGE_ZERO_DROP_KEYS = frozenset(
    {"reported_input_tokens", "reported_output_tokens", "context_usage_ratio", "duration_api_ms"}
)


def _strict_equal(a, b) -> bool:
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_strict_equal(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_strict_equal(x, y) for x, y in zip(a, b))
    return a == b


def _compact_projection(disk_job: dict) -> dict:
    """Mirror `ligong.cli._compact_task_payload` exactly."""
    out = {}
    for key, val in disk_job.items():
        if val is None:
            continue
        if key in _EMPTY_STR_DROP_KEYS and val == "":
            continue
        if key in _ZERO_NOISE_DROP_KEYS and not isinstance(val, bool) and val == 0:
            continue
        if key == "read_only" and val is False:
            continue
        if key == "usage" and isinstance(val, dict):
            usage = {
                uk: uv
                for uk, uv in val.items()
                if uv is not None
                and not (uk in _USAGE_ZERO_DROP_KEYS and not isinstance(uv, bool) and uv == 0)
            }
            if usage:
                out[key] = usage
            continue
        out[key] = val
    return out


def matches_disk_result(stdout_job: dict, disk_job: dict) -> bool:
    """Verify CLI stdout JSON is either identical to disk result.json or its exact compact projection."""
    return _strict_equal(stdout_job, disk_job) or _strict_equal(
        stdout_job, _compact_projection(disk_job)
    )


def measure(events: list[dict], route: str, lines: list[str], runs: Path) -> dict:
    """只提取可公开的计数和核验结果，原始事件留在本地临时目录。"""
    usage = [e["usage"] for e in events if e.get("type") == "turn.completed" and e.get("usage")]
    items = [e["item"] for e in events if e.get("type") == "item.completed"]
    calls = [item for item in items if item["type"] == "command_execution"]
    replies = [item["text"] for item in items if item["type"] == "agent_message"]
    if len(usage) != 1:
        raise ValueError("Expected exactly one completed Codex turn with usage")
    tokens = usage[0]
    if not 0 <= tokens["cached_input_tokens"] <= tokens["input_tokens"]:
        raise ValueError("Invalid cache counters")
    call = calls[0] if calls else {}
    output = call.get("aggregated_output", "")
    truth = expected(lines)
    data = {
        "input_tokens": tokens["input_tokens"],
        "cached_input_tokens": tokens["cached_input_tokens"],
        "output_tokens": tokens["output_tokens"],
        "reasoning_output_tokens": tokens.get("reasoning_output_tokens"),
        "total_tokens": tokens["input_tokens"] + tokens["output_tokens"],
        "commands": len(calls),
        "command_ok": len(calls) == 1
        and command_matches(call["command"], route)
        and type(call["exit_code"]) is int
        and call["exit_code"] == 0,
        "answer_ok": bool(replies) and read_json(replies[-1]) == truth,
    }
    if route == "delegated":
        job = read_json(output)
        if not isinstance(job, dict):
            job = {}
        task_id = job.get("task_id", "")
        valid_task_id = isinstance(task_id, str) and re.fullmatch(r"q-[a-f0-9]{8}", task_id) is not None
        disk_job = None
        if valid_task_id:
            result_path = runs / task_id / "result.json"
            if result_path.is_file():
                disk_job = read_json(result_path.read_text())
        disk_usage = disk_job.get("usage", {}) if isinstance(disk_job, dict) else {}
        job_usage = job.get("usage", {}) if isinstance(job.get("usage"), dict) else {}
        usage_info = disk_usage if isinstance(disk_usage, dict) and disk_usage else job_usage
        data["source_ok"] = (
            valid_task_id
            and isinstance(disk_job, dict)
            and matches_disk_result(job, disk_job)
            and disk_job.get("status") == "completed"
            and disk_job.get("read_only") is True
            and type(disk_job.get("exit_code")) is int
            and disk_job.get("exit_code") == 0
            and job.get("status") == "completed"
            and job.get("read_only") is True
            and type(job.get("exit_code")) is int
            and job.get("exit_code") == 0
        )
        data["worker"] = {
            "model": job.get("model"),
            "effort": job.get("reasoning_effort"),
            "turns": job.get("turns_completed"),
            "seconds": job.get("duration_seconds"),
            "plain_json_ok": read_json(job.get("result")) == truth,
            "content_ok": worker_content(job.get("result")) == truth,
            "reported_input_tokens": usage_info.get("reported_input_tokens"),
            "reported_output_tokens": usage_info.get("reported_output_tokens"),
        }
    else:
        target = lines if route == "full" else [line for line in lines if " ERROR " in line]
        data["source_ok"] = output.splitlines() == target
    return data


def run_case(base: Path, args, rep: int, size: int, route: str) -> dict:
    case = base / f"{rep:02}-{size:03}-{route}"
    cwd = case / "input"
    cwd.mkdir(parents=True)
    lines = log_lines(size)
    sample = "\n".join(lines) + "\n"
    (cwd / "app.log").write_text(sample, encoding="utf-8")
    runs = case / "runs"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LIGONG_", "QODER", "CODEX_"))}
    if "CODEX_HOME" in os.environ:
        env["CODEX_HOME"] = os.environ["CODEX_HOME"]
    env.update(
        PATH=str(ROOT / ".venv/bin") + os.pathsep + env["PATH"],
        PWD=str(cwd),
        LIGONG_RUNS_DIR=str(runs),
        LIGONG_STATS_FILE=str(case / "stats.jsonl"),
        LIGONG_TRACE="0",
        PYTHONDONTWRITEBYTECODE="1",
    )
    command = [
        "codex",
        "exec",
        "--json",
        "--ephemeral",
        "--skip-git-repo-check",
        "--ignore-user-config",
        "--sandbox",
        "workspace-write",
        "-c",
        "sandbox_workspace_write.network_access=true",
        "-m",
        args.model,
        "-c",
        f"model_reasoning_effort={json.dumps(args.effort)}",
        "-C",
        str(cwd),
        "-",
    ]
    start = time.monotonic()
    proc = subprocess.run(
        command, input=prompt(route), capture_output=True, text=True, cwd=cwd, env=env, check=False
    )
    seconds = round(time.monotonic() - start, 2)
    events = [json.loads(line) for line in proc.stdout.splitlines() if line.startswith("{")]
    with (case / "events.jsonl").open("w", encoding="utf-8") as stream:
        for event in events:
            kind = event.get("item", {}).get("type")
            if kind in ("command_execution", "agent_message") or event.get("type") == "turn.completed":
                stream.write(json.dumps(event, ensure_ascii=False) + "\n")
    if proc.returncode:
        (case / "error.log").write_text(proc.stderr, encoding="utf-8")
        raise RuntimeError(f"Codex failed in {case.name}, exit {proc.returncode}")
    result = measure(events, route, lines, runs)
    result["fixture_intact"] = (cwd / "app.log").read_text() == sample
    return {"rep": rep, "rows": size, "route": route, "seconds": seconds, **result}


def schedule(rounds: int):
    for i in range(rounds):
        for size in SIZES[i % 3 :] + SIZES[: i % 3]:
            for route in ROUTES[i % 3 :] + ROUTES[: i % 3]:
                yield i + 1, size, route


def run(args) -> dict:
    for name in ("codex", "qodercli", "bwrap"):
        if not shutil.which(name):
            raise RuntimeError(f"Missing {name}")
    if not (ROOT / ".venv/bin/ligong").is_file():
        raise RuntimeError("Run uv sync first")
    base = Path(tempfile.mkdtemp(prefix="ligong-live-"))
    print("Local evidence:", base, flush=True)
    report = {
        "date": time.strftime("%Y-%m-%d"),
        "timezone": time.strftime("%z"),
        "codex_cli": subprocess.check_output(["codex", "--version"], text=True).strip(),
        "model": args.model,
        "effort": args.effort,
        "rounds": args.rounds,
        "inputs_sha256": {
            str(n): hashlib.sha256(("\n".join(log_lines(n)) + "\n").encode()).hexdigest() for n in SIZES
        },
        "trials": [],
    }
    for rep, size, route in schedule(args.rounds):
        result = run_case(base, args, rep, size, route)
        report["trials"].append(result)
        (base / "measurements.json").write_text(json.dumps(report, indent=2) + "\n")
        print(rep, size, route, result, flush=True)
    return report


def validated(trial: dict) -> bool:
    # 验收以主模型最终交付给用户的答案为准，另列 Worker 内容与格式。
    return all(trial[k] for k in ("command_ok", "source_ok", "answer_ok", "fixture_intact"))


def summarize(report: dict) -> list[dict]:
    """组内取各会话的中位数。检查完整配对和计数，未通过验收的样本不静默剔除。"""
    trials = report["trials"]
    pairs = [(t["rep"], t["rows"], t["route"]) for t in trials]
    if sorted(pairs) != sorted(schedule(report["rounds"])):
        raise ValueError("Missing or duplicate trial")
    for size in SIZES:
        text = "\n".join(log_lines(size)) + "\n"
        if hashlib.sha256(text.encode()).hexdigest() != report["inputs_sha256"][str(size)]:
            raise ValueError(f"Unexpected log contents for {size} rows")
    for t in trials:
        if t["total_tokens"] != t["input_tokens"] + t["output_tokens"]:
            raise ValueError("Inconsistent token totals")
        if not 0 <= t["cached_input_tokens"] <= t["input_tokens"] or t["total_tokens"] <= 0:
            raise ValueError("Invalid usage")
    summary = []
    for size in SIZES:
        for route in ROUTES:
            group = [t for t in trials if t["rows"] == size and t["route"] == route]
            summary.append(
                {
                    "rows": size,
                    "route": route,
                    "valid": sum(validated(t) for t in group),
                    "trials": len(group),
                    "median_tokens": statistics.median(t["total_tokens"] for t in group),
                    "min_tokens": min(t["total_tokens"] for t in group),
                    "max_tokens": max(t["total_tokens"] for t in group),
                    "median_excluding_cached": statistics.median(
                        t["total_tokens"] - t["cached_input_tokens"] for t in group
                    ),
                    "median_seconds": statistics.median(t["seconds"] for t in group),
                }
            )
    return summary


def replay(t: dict, root: Path) -> dict:
    case = root / f"{t['rep']:02}-{t['rows']:03}-{t['route']}"
    events = [json.loads(line) for line in (case / "events.jsonl").read_text().splitlines()]
    lines = log_lines(t["rows"])
    actual = measure(events, t["route"], lines, case / "runs")
    actual["fixture_intact"] = (case / "input/app.log").read_text() == "\n".join(lines) + "\n"
    return actual


def check_evidence(report: dict, root: Path) -> None:
    """从本地 CLI 事件和 Worker 结果重算各行计数，公开文件不含机器路径。"""
    for t in report["trials"]:
        if any(t[key] != value for key, value in replay(t, root).items()):
            raise ValueError(f"Evidence differs for {t['rep']} / {t['rows']} / {t['route']}")


def display(report: dict) -> None:
    summary = summarize(report)
    print(report["codex_cli"], report["model"], report["effort"])
    totals = {}
    for route in ROUTES:
        group = [t for t in report["trials"] if t["route"] == route]
        totals[route] = sum(t["total_tokens"] for t in group)
        print(
            f"{route} 合计 {totals[route]:,} 个主模型 Token，耗时 {sum(t['seconds'] for t in group):.2f} 秒"
        )
    saving = totals["full"] - totals["delegated"]
    print(f"委派相对读全文合计节省 {saving:+,} 个 Token（{saving / totals['full']:+.1%}）")
    print("行数 | 路径 | 验收 | 主模型 Token 中位数 [最少–最多] | 扣缓存后中位数 | 耗时中位数")
    for item in summary:
        print(
            f"{item['rows']:>3} | {item['route']:>9} | {item['valid']}/{item['trials']} | "
            f"{item['median_tokens']:,} [{item['min_tokens']:,}–{item['max_tokens']:,}] | "
            f"{item['median_excluding_cached']:,} | {item['median_seconds']:.2f}s"
        )
    workers = [t["worker"] for t in report["trials"] if t["route"] == "delegated"]
    print(
        f"Worker 内容正确 {sum(w['content_ok'] for w in workers)}/{len(workers)}，"
        f"直接返回正确的纯 JSON {sum(w['plain_json_ok'] for w in workers)}/{len(workers)}"
    )
    for size in SIZES:
        by_route = {t["route"]: t for t in summary if t["rows"] == size}
        for baseline in ("full", "grep"):
            control = by_route[baseline]
            delegated = by_route["delegated"]
            if any(s["valid"] != s["trials"] for s in (control, delegated)):
                print(f"{size} 行对比 {baseline} 有样本未通过验收，请同时检查准确率。")
            delta = delegated["median_tokens"] - control["median_tokens"]
            change = abs(delta) / control["median_tokens"]
            direction = "多用" if delta > 0 else "少用"
            print(f"{size} 行委派相对 {baseline} {direction} {abs(delta):,} 个 Token（{change:.1%}）")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument(
        "--report",
        type=Path,
        default=Path(__file__).with_name("measurements.json"),
        help="从文件核算，不运行任何模型。",
    )
    options.add_argument(
        "--live",
        action="store_true",
        help="实际使用当前账号额度。每轮运行 9 次 codex exec，含 3 次 Qoder 委派。",
    )
    parser.add_argument(
        "--evidence", type=Path, help="从同一次测试的本地原始事件重新核验已保存的测量文件。"
    )
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--model", default="gpt-6.3-astra")
    parser.add_argument("--effort", default="medium")
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be positive")
    if args.live and args.evidence:
        parser.error("Use --evidence with an existing report")
    report = run(args) if args.live else json.loads(args.report.read_text(encoding="utf-8"))
    if args.evidence:
        check_evidence(report, args.evidence)
        print("本地原始事件核验通过。")
    display(report)


if __name__ == "__main__":
    main()
