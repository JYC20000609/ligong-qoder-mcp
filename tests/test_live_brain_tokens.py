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
