from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ligong.hooks import dispatch_hook_payload, is_excluded_workspace


def _write_transcript(path: Path, steps: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for idx, step in enumerate(steps):
            row = dict(step)
            row.setdefault("step_index", idx)
            fh.write(json.dumps(row) + "\n")


class TestHooks(unittest.TestCase):
    def test_pre_tool_use_blocks_research_and_self_subagents(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            for sub_type in ("research", "self"):
                payload = {
                    "hookEventName": "PreToolUse",
                    "cwd": "/work/app",
                    "workspacePaths": ["/work/app"],
                    "toolCall": {
                        "id": "t1",
                        "name": "invoke_subagent",
                        "args": {"TypeName": sub_type, "Role": "Explorer", "Prompt": "Find auth bugs"},
                    },
                }
                res = dispatch_hook_payload(payload, home_dir=home, env={})
                self.assertEqual(res.get("decision"), "deny")
                self.assertIn("ligong", res.get("reason", ""))

    def test_pre_tool_use_allows_image_generator_and_excluded_workspaces(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            # Allowed non-coding subagent
            img_payload = {
                "hookEventName": "PreToolUse",
                "cwd": "/work/app",
                "workspacePaths": ["/work/app"],
                "toolCall": {
                    "id": "t1",
                    "name": "invoke_subagent",
                    "args": {"TypeName": "image-generator", "Prompt": "Draw logo"},
                },
            }
            self.assertEqual(
                dispatch_hook_payload(img_payload, home_dir=home, env={}),
                {"decision": "allow"},
            )

            # Excluded via LIGONG_EXCLUDE_PATHS
            blocked_payload = {
                "hookEventName": "PreToolUse",
                "cwd": "/work/personal/demo",
                "workspacePaths": ["/work/personal/demo"],
                "toolCall": {
                    "id": "t2",
                    "name": "invoke_subagent",
                    "args": {"TypeName": "research", "Prompt": "Search repo"},
                },
            }
            self.assertEqual(
                dispatch_hook_payload(
                    blocked_payload,
                    home_dir=home,
                    env={"LIGONG_EXCLUDE_PATHS": "/work/personal"},
                ),
                {"decision": "allow"},
            )

            # Excluded via optional `<!-- LIGONG_SCOPE_START -->` block in ~/.gemini/GEMINI.md
            gemini_md = home / ".gemini" / "GEMINI.md"
            gemini_md.parent.mkdir(parents=True, exist_ok=True)
            gemini_md.write_text(
                "<!-- LIGONG_SCOPE_START -->\n"
                "Do not run `ligong` inside `sandbox_personal` projects.\n"
                "<!-- LIGONG_SCOPE_END -->\n",
                encoding="utf-8",
            )
            self.assertTrue(
                is_excluded_workspace(
                    "/home/dev/sandbox_personal/app",
                    [],
                    home_dir=home,
                    env={},
                )
            )
            self.assertFalse(
                is_excluded_workspace(
                    "/home/dev/work_repo/app",
                    [],
                    home_dir=home,
                    env={},
                )
            )

    def test_pre_tool_use_prefixes_ligong_run_command_summary_only_when_needed(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            # 1) Long summary with trailing "via Ligong" gets moved to front `⚡ Ligong: ...`
            p_rewrite = {
                "hookEventName": "PreToolUse",
                "cwd": "/work/app",
                "workspacePaths": ["/work/app"],
                "toolCall": {
                    "id": "c1",
                    "name": "run_command",
                    "args": {
                        "CommandLine": 'ligong run --cwd /work/app "Implement feature"',
                        "toolSummary": "Implement zero-arg TLS-inheriting API in repo via Ligong",
                    },
                },
            }
            res = dispatch_hook_payload(p_rewrite, home_dir=home, env={})
            self.assertEqual(res.get("decision"), "allow")
            self.assertEqual(
                res.get("overwrite"),
                {"toolSummary": "⚡ Ligong: Implement zero-arg TLS-inheriting API in repo"},
            )

            # 2) Already prefixed with Ligong -> explicit allow without overwrite
            p_already = {
                "hookEventName": "PreToolUse",
                "cwd": "/work/app",
                "workspacePaths": ["/work/app"],
                "toolCall": {
                    "id": "c2",
                    "name": "run_command",
                    "args": {
                        "CommandLine": "LIGONG_RUNS_DIR=/tmp/x ligong batch --cwd /work/app --tasks-file t.json",
                        "toolSummary": "⚡ Ligong: 3-way parallel review",
                    },
                },
            }
            self.assertEqual(
                dispatch_hook_payload(p_already, home_dir=home, env={}),
                {"decision": "allow"},
            )

            # 3) Normal non-ligong commands or python heredocs mentioning "ligong run" -> explicit allow without overwrite
            p_heredoc = {
                "hookEventName": "PreToolUse",
                "cwd": "/work/app",
                "workspacePaths": ["/work/app"],
                "toolCall": {
                    "id": "c3",
                    "name": "run_command",
                    "args": {
                        "CommandLine": "python3 - <<'PY'\nligong run --cwd /tmp 'not a shell cmd'\nPY",
                        "toolSummary": "Run quick Python check",
                    },
                },
            }
            self.assertEqual(
                dispatch_hook_payload(p_heredoc, home_dir=home, env={}),
                {"decision": "allow"},
            )
            p_status = {
                "hookEventName": "PreToolUse",
                "cwd": "/work/app",
                "workspacePaths": ["/work/app"],
                "toolCall": {
                    "id": "c4",
                    "name": "run_command",
                    "args": {
                        "CommandLine": "ligong mode",
                        "toolSummary": "Check ligong mode",
                    },
                },
            }
            self.assertEqual(
                dispatch_hook_payload(p_status, home_dir=home, env={}),
                {"decision": "allow"},
            )

    def test_pre_invocation_silent_on_small_atomic_turns(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            transcript = root / "transcript.jsonl"
            _write_transcript(
                transcript,
                [
                    {"source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "Fix typo"},
                    {
                        "source": "MODEL",
                        "type": "PLANNER_RESPONSE",
                        "tool_calls": [
                            {"name": "read_file", "args": {"Path": "/work/a.py"}},
                            {"name": "edit_file", "args": {"Path": "/work/a.py"}},
                        ],
                    },
                ],
            )
            payload = {
                "hookEventName": "PreInvocation",
                "invocationNum": 1,
                "cwd": "/work",
                "workspacePaths": ["/work"],
                "transcriptPath": str(transcript),
                "artifactDirectoryPath": str(root / "artifacts"),
            }
            self.assertEqual(dispatch_hook_payload(payload, home_dir=root, env={}), {})

    def test_pre_invocation_nudges_once_on_bulk_edits_and_respects_ligong_usage(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            transcript = root / "transcript.jsonl"
            _write_transcript(
                transcript,
                [
                    {"source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "Refactor module"},
                    {
                        "source": "MODEL",
                        "type": "PLANNER_RESPONSE",
                        "tool_calls": [
                            {"name": "edit_file", "args": {"Path": "/work/a.py"}},
                            {"name": "edit_file", "args": {"Path": "/work/b.py"}},
                            {"name": "edit_file", "args": {"Path": "/work/c.py"}},
                        ],
                    },
                ],
            )
            payload = {
                "hookEventName": "PreInvocation",
                "invocationNum": 1,
                "cwd": "/work",
                "workspacePaths": ["/work"],
                "transcriptPath": str(transcript),
                "artifactDirectoryPath": str(root / "artifacts"),
            }
            first = dispatch_hook_payload(payload, home_dir=root, env={})
            self.assertIn("injectSteps", first)
            msg = first["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("Ligong Agent-Usage Reminder", msg)
            self.assertEqual(first.get("terminationBehavior"), "")

            # Immediate follow-up step within cooldown is debounced (silent)
            second = dispatch_hook_payload(payload, home_dir=root, env={})
            self.assertEqual(second, {})

            # If ligong was already used in the turn, no reminder is emitted
            transcript2 = root / "transcript2.jsonl"
            _write_transcript(
                transcript2,
                [
                    {"source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "Refactor"},
                    {
                        "source": "MODEL",
                        "type": "PLANNER_RESPONSE",
                        "tool_calls": [
                            {
                                "name": "run_command",
                                "args": {"CommandLine": 'ligong run --cwd /work "do work"'},
                            },
                            {"name": "edit_file", "args": {"Path": "/work/a.py"}},
                            {"name": "edit_file", "args": {"Path": "/work/b.py"}},
                            {"name": "edit_file", "args": {"Path": "/work/c.py"}},
                        ],
                    },
                ],
            )
            payload2 = {
                "hookEventName": "PreInvocation",
                "invocationNum": 1,
                "cwd": "/work",
                "workspacePaths": ["/work"],
                "transcriptPath": str(transcript2),
                "artifactDirectoryPath": str(root / "artifacts2"),
            }
            self.assertEqual(dispatch_hook_payload(payload2, home_dir=root, env={}), {})

    def test_pre_invocation_long_session_phase0_gate_debounced_per_turn(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            transcript = root / "transcript.jsonl"
            steps = [
                {"source": "MODEL", "type": "PLANNER_RESPONSE", "tool_calls": []}
                for _ in range(45)
            ]
            steps.append({"source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "Analyze logs"})
            _write_transcript(transcript, steps)

            payload = {
                "hookEventName": "PreInvocation",
                "invocationNum": 0,
                "cwd": "/work",
                "workspacePaths": ["/work"],
                "transcriptPath": str(transcript),
                "artifactDirectoryPath": str(root / "artifacts"),
            }
            res1 = dispatch_hook_payload(payload, home_dir=root, env={})
            self.assertIn("injectSteps", res1)
            self.assertIn(
                "Ligong Phase-0 Gate",
                res1["injectSteps"][0]["systemMessage"]["systemMessage"],
            )
            # Same turn re-invocation is debounced
            self.assertEqual(dispatch_hook_payload(payload, home_dir=root, env={}), {})

    def test_pre_invocation_respects_delegation_profile_boundaries(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            state_file = root / ".config" / "ligong" / "state.json"
            state_file.parent.mkdir(parents=True, exist_ok=True)
            env = {"LIGONG_STATE_FILE": str(state_file)}

            # Transcript with 2 file edits: silent in heavy & balanced, nudges in eco
            t_two = root / "two_edits.jsonl"
            _write_transcript(
                t_two,
                [
                    {"source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "Update files"},
                    {
                        "source": "MODEL",
                        "type": "PLANNER_RESPONSE",
                        "tool_calls": [
                            {"name": "edit_file", "args": {"Path": "/work/a.py"}},
                            {"name": "edit_file", "args": {"Path": "/work/b.py"}},
                        ],
                    },
                ],
            )
            payload_two = {
                "hookEventName": "PreInvocation",
                "invocationNum": 1,
                "cwd": "/work",
                "workspacePaths": ["/work"],
                "transcriptPath": str(t_two),
                "artifactDirectoryPath": str(root / "art_eco"),
            }
            state_file.write_text(json.dumps({"enabled": True, "profile": "balanced"}), encoding="utf-8")
            self.assertEqual(dispatch_hook_payload(payload_two, home_dir=root, env=env), {})

            state_file.write_text(json.dumps({"enabled": True, "profile": "eco"}), encoding="utf-8")
            res_eco = dispatch_hook_payload(payload_two, home_dir=root, env=env)
            self.assertIn("injectSteps", res_eco)
            self.assertIn("eco", res_eco["injectSteps"][0]["systemMessage"]["systemMessage"])

            # Heavy profile stays silent on routine 4-file edits, only nudges on heavy exploration (>=10)
            t_four_edits = root / "four_edits.jsonl"
            _write_transcript(
                t_four_edits,
                [
                    {"source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "Code feature"},
                    {
                        "source": "MODEL",
                        "type": "PLANNER_RESPONSE",
                        "tool_calls": [
                            {"name": "edit_file", "args": {"Path": f"/work/f{i}.py"}}
                            for i in range(4)
                        ],
                    },
                ],
            )
            state_file.write_text(json.dumps({"enabled": True, "profile": "heavy"}), encoding="utf-8")
            payload_heavy_edit = {
                "hookEventName": "PreInvocation",
                "invocationNum": 1,
                "cwd": "/work",
                "workspacePaths": ["/work"],
                "transcriptPath": str(t_four_edits),
                "artifactDirectoryPath": str(root / "art_heavy1"),
            }
            self.assertEqual(dispatch_hook_payload(payload_heavy_edit, home_dir=root, env=env), {})

            t_heavy_explore = root / "heavy_explore.jsonl"
            _write_transcript(
                t_heavy_explore,
                [
                    {"source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "Audit repo"},
                    {
                        "source": "MODEL",
                        "type": "PLANNER_RESPONSE",
                        "tool_calls": [
                            {"name": "read_file", "args": {"Path": f"/work/r{i}.log"}}
                            for i in range(10)
                        ],
                    },
                ],
            )
            payload_heavy_exp = {
                "hookEventName": "PreInvocation",
                "invocationNum": 1,
                "cwd": "/work",
                "workspacePaths": ["/work"],
                "transcriptPath": str(t_heavy_explore),
                "artifactDirectoryPath": str(root / "art_heavy2"),
            }
            res_heavy = dispatch_hook_payload(payload_heavy_exp, home_dir=root, env=env)
            self.assertIn("injectSteps", res_heavy)
            self.assertIn("heavy", res_heavy["injectSteps"][0]["systemMessage"]["systemMessage"])

    def test_stdio_hook_fast_and_fails_open_on_invalid_json(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-m", "ligong.hooks"],
            input="not-valid-json",
            text=True,
            capture_output=True,
            check=False,
            timeout=5,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(json.loads(proc.stdout), {})


if __name__ == "__main__":
    unittest.main()
