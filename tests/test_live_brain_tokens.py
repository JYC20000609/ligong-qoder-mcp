"""Offline checks for the benchmark. Tests never invoke Codex or Qoder."""

import json
import tempfile
import unittest
from pathlib import Path

from benchmarks import live_brain_tokens as bench


class BrainTokenBenchmarkTests(unittest.TestCase):
    def test_schedule_balances_each_position(self):
        trials = list(bench.schedule(3))
        self.assertEqual(len(trials), 27)
        self.assertEqual(len(set(trials)), 27)
        for size in bench.SIZES:
            order = [route for _, n, route in trials if n == size]
            for pos in range(3):
                self.assertEqual(set(order[pos::3]), set(bench.ROUTES))

    def test_oracle(self):
        self.assertEqual(
            bench.expected(bench.log_lines(10)),
            {
                "parser": [1, "12:00:00"],
                "gateway": [1, "12:00:08"],
            },
        )
        self.assertEqual(
            bench.expected(bench.log_lines(500)),
            {
                "parser": [21, "12:08:00"],
                "gateway": [21, "12:08:08"],
                "storage": [21, "12:08:16"],
            },
        )

    @staticmethod
    def events(route, output, answer):
        return [
            {
                "type": "item.completed",
                "item": {
                    "type": "command_execution",
                    "command": bench.COMMANDS[route],
                    "exit_code": 0,
                    "aggregated_output": output,
                },
            },
            {"type": "item.completed", "item": {"type": "agent_message", "text": answer}},
            {
                "type": "turn.completed",
                "usage": {
                    "input_tokens": 500,
                    "cached_input_tokens": 400,
                    "output_tokens": 60,
                    "reasoning_output_tokens": 40,
                },
            },
        ]

    def test_cache_and_reasoning_are_subsets(self):
        lines = bench.log_lines(10)
        events = self.events("full", "\n".join(lines), json.dumps(bench.expected(lines)))
        with tempfile.TemporaryDirectory() as d:
            record = bench.measure(events, "full", lines, Path(d))
            self.assertEqual(record["total_tokens"], 560)
            self.assertTrue(record["source_ok"] and record["answer_ok"])
            events[0]["item"]["aggregated_output"] = "\n".join(lines[:-1])
            self.assertFalse(bench.measure(events, "full", lines, Path(d))["source_ok"])
            with self.assertRaises(ValueError):
                bench.measure(events[:-1], "full", lines, Path(d))

    def test_worker_json_format_and_final_delivery_are_independent(self):
        lines = bench.log_lines(100)
        answer = json.dumps(bench.expected(lines))
        worker = {
            "task_id": "q-12345678",
            "read_only": True,
            "status": "completed",
            "exit_code": 0,
            "result": f"```json\n{answer}\n```",
        }
        events = self.events("delegated", json.dumps(worker), answer)
        with tempfile.TemporaryDirectory() as d:
            runs = Path(d)
            self.assertFalse(bench.measure(events, "delegated", lines, runs)["source_ok"])
            job = runs / worker["task_id"]
            job.mkdir()
            (job / "result.json").write_text(json.dumps(worker))
            record = bench.measure(events, "delegated", lines, runs)
            self.assertTrue(record["source_ok"] and record["answer_ok"])
            self.assertTrue(record["worker"]["content_ok"])
            self.assertFalse(record["worker"]["plain_json_ok"])
            events[1]["item"]["text"] = "{}"
            self.assertFalse(bench.measure(events, "delegated", lines, runs)["answer_ok"])

    def test_compact_stdout_matches_full_disk_result_json(self):
        from ligong.cli import _compact_task_payload

        lines = bench.log_lines(100)
        answer = json.dumps(bench.expected(lines))
        full_disk = {
            "task_id": "q-abcdef12",
            "backend": "qoder",
            "model": "Qwen4-Max",
            "reasoning_effort": "max",
            "read_only": True,
            "status": "completed",
            "exit_code": 0,
            "turns_completed": 2,
            "duration_seconds": 12.3,
            "idle_seconds": 0,
            "preexisting_files_excluded": 0,
            "error": None,
            "stderr": "",
            "git_status": "",
            "git_diff_stat": "",
            "git_diff": "",
            "result": answer,
            "usage": {
                "reported_input_tokens": 0,
                "reported_output_tokens": 0,
                "duration_api_ms": 0,
                "context_usage_ratio": None,
            },
        }
        compact_stdout = _compact_task_payload(full_disk)
        self.assertNotEqual(compact_stdout, full_disk)
        events = self.events("delegated", json.dumps(compact_stdout), answer)
        with tempfile.TemporaryDirectory() as d:
            runs = Path(d)
            job_dir = runs / full_disk["task_id"]
            job_dir.mkdir()
            (job_dir / "result.json").write_text(json.dumps(full_disk), encoding="utf-8")
            record = bench.measure(events, "delegated", lines, runs)
            self.assertTrue(record["source_ok"])
            self.assertTrue(record["answer_ok"])
            self.assertEqual(record["worker"]["reported_input_tokens"], 0)

            # Tampering or omitting a non-empty disk field must still fail source_ok
            tampered = dict(compact_stdout, turns_completed=99)
            bad_events = self.events("delegated", json.dumps(tampered), answer)
            self.assertFalse(bench.measure(bad_events, "delegated", lines, runs)["source_ok"])

            truncated = dict(compact_stdout)
            truncated.pop("result")
            trunc_events = self.events("delegated", json.dumps(truncated), answer)
            self.assertFalse(bench.measure(trunc_events, "delegated", lines, runs)["source_ok"])

            # Omitting non-noise zero fields (e.g. idle_timeout_seconds=0) or False vs 0 must fail
            with_zero_timeout = dict(full_disk, idle_timeout_seconds=0)
            self.assertFalse(bench.matches_disk_result(compact_stdout, with_zero_timeout))
            bool_vs_int = dict(compact_stdout, exit_code=False)
            self.assertFalse(bench.matches_disk_result(bool_vs_int, full_disk))

            # Path-traversal task_id must fail without reading disk
            bad_id = dict(compact_stdout, task_id="../escape")
            bad_id_events = self.events("delegated", json.dumps(bad_id), answer)
            self.assertFalse(bench.measure(bad_id_events, "delegated", lines, runs)["source_ok"])

    def test_summary_keeps_every_attempt_and_compares_full_sessions(self):
        import hashlib

        report = {
            "rounds": 3,
            "inputs_sha256": {},
            "trials": [],
        }
        for n in bench.SIZES:
            fixture = "\n".join(bench.log_lines(n)) + "\n"
            report["inputs_sha256"][str(n)] = hashlib.sha256(fixture.encode()).hexdigest()
        for rep, rows, route in bench.schedule(3):
            tokens = (20, 100, 30)[rep - 1]
            report["trials"].append(
                {
                    "rep": rep,
                    "rows": rows,
                    "route": route,
                    "input_tokens": tokens - 5,
                    "output_tokens": 5,
                    "cached_input_tokens": 10,
                    "total_tokens": tokens,
                    "seconds": rep,
                    "command_ok": True,
                    "source_ok": True,
                    "answer_ok": rep != 2,
                    "fixture_intact": True,
                }
            )
        for item in bench.summarize(report):
            self.assertEqual(item["valid"], 2)
            self.assertEqual(item["median_tokens"], 30)
            self.assertEqual(item["median_excluding_cached"], 20)
        report["trials"][0]["total_tokens"] += 1
        with self.assertRaises(ValueError):
            bench.summarize(report)
        report["trials"].pop(0)
        with self.assertRaises(ValueError):
            bench.summarize(report)
