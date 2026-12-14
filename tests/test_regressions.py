"""Synthetic workers and Git fixtures. No real credentials or external services."""

from __future__ import annotations

import asyncio
import contextlib
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ligong import cli, git_ops, jobs, server, setup


def fake_worker(root):
    stub = root / "stub"
    stub.write_text(
        f"#!{sys.executable}\n"
        + """
import json, os, sys, time
from pathlib import Path
prompt = sys.argv[-1]
if prompt == 'write':
    try:
        Path("marker").write_text("change")
        result = "wrote"
    except OSError:
        result = "denied"
    print(json.dumps(dict(type="result", result=result)))
elif prompt == "banner":
    print("starting runtime")
elif prompt == "no-payload":
    print('{"type":"result","subtype":"success"}')
elif prompt == "sandbox":
    for directory in [Path.home()/'.qoder/logs', Path.home()/'.config', Path('/tmp')]:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / 'fixture.tmp').write_text('session')
    assert (Path.home()/'.qoder/settings.json').read_text() == '{}'
    assert Path('input.txt').read_text() == 'test'
    try:
        Path('input.txt').write_text('unsafe')
    except OSError:
        pass
    Path(os.environ['LIGONG_OUTPUT_DIR'], 'report.txt').write_text('done')
    print(json.dumps(dict(type='result', result='ok')))
elif prompt == "hold":
    Path('early').write_text('first')
    for _ in range(500):
        if (Path.home() / 'release').exists():
            break
        time.sleep(.01)
    Path('late').write_text('last')
    print(json.dumps(dict(type='result', result='done')))
elif prompt == "empty":
    pass
elif prompt == "diagnostic":
    for _ in range(30):
        print("retrying", file=sys.stderr, flush=True)
        time.sleep(.05)
elif prompt == 'stream-error':
    print(json.dumps(dict(type='result', is_error=True, result='fixture failure')))
elif prompt == 'oversize':
    print("x" * (10 * 1024 * 1024 + 1024), flush=True)
    for _ in range(80):
        if Path("after-return").exists():
            Path("unexpected-write").write_text("still active")
            break
        time.sleep(.01)
else:
    if prompt == 'sleep':
        time.sleep(0.4)
    print(json.dumps(dict(type='result', is_error=False, result='ok')))
""",
        encoding="utf-8",
    )
    stub.chmod(0o700)
    return stub


def git(directory, *args):
    return subprocess.run(
        ["git", "-C", str(directory), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


class IsolatedReview(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        env = patch.dict(
            os.environ,
            HOME=str(self.root),
            LIGONG_DEFAULT_BACKEND="qoder",
            QODERCLI_BIN=str(fake_worker(self.root)),
            CODEX_BIN="/nonexistent/codex",
            LIGONG_RUNS_DIR=str(self.root / "runs"),
            LIGONG_STATS_FILE=str(self.root / "stats.jsonl"),
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            LIGONG_QUIET="1",
        )
        for guard in (
            env,
            patch.object(git_ops, "DEFAULT_WORKTREE_ROOT", self.root / "worktrees"),
            patch.dict(server._TASKS, clear=True),
        ):
            guard.start()
            self.addCleanup(guard.stop)


class GitReview(IsolatedReview):
    def setUp(self):
        super().setUp()
        self.repo = self.root / self._testMethodName
        self.repo.mkdir()
        git(self.repo, "init", "-b", "main")
        git(self.repo, "config", "user.name", "Test")
        git(self.repo, "config", "user.email", "test@example.invalid")
        git(self.repo, "commit", "--allow-empty", "-m", "base")

    async def test_merge_rejects_mismatched_branch(self):
        wt, branch = await git_ops.create_worktree(str(self.repo), "a")
        (Path(wt) / "a.txt").write_text("changes in A")
        git(self.repo, "branch", "qoder/b")
        result = await git_ops.merge_worktree_branch(str(self.repo), wt, "qoder/b")
        self.assertFalse(result["ok"], result)
        self.assertTrue((Path(wt) / "a.txt").exists())
        self.assertEqual(git(wt, "branch", "--show-current"), branch)
        self.assertEqual(git(wt, "rev-parse", "HEAD"), git(self.repo, "rev-parse", "HEAD"))

    async def test_clean_protects_unrelated_branch(self):
        wt, _ = await git_ops.create_worktree(str(self.repo), "discard")
        git(self.repo, "switch", "-c", "unrelated")
        git(self.repo, "commit", "--allow-empty", "-m", "local work")
        git(self.repo, "switch", "main")
        result = await git_ops.remove_worktree(
            str(self.repo), wt, branch="unrelated", delete_branch=True, force=True
        )
        self.assertTrue(git(self.repo, "branch", "--list", "unrelated"), result)
        self.assertTrue(Path(wt).is_dir())

    async def test_committed_change_visible_in_review(self):
        rec = await server._prepare_task_record(
            "ok", str(self.repo), use_worktree=True, worktree_name="review", model=None
        )
        wt = Path(rec.exec_cwd)
        (wt / "new.txt").write_text("worker committed this\n")
        git(wt, "add", "new.txt")
        git(wt, "commit", "-m", "fixture")
        await server._execute_task(
            rec,
            reasoning_effort=None,
            permission_mode="default",
            resume_session_id=None,
            append_system_prompt=None,
        )
        self.assertIn("worker committed this", rec.git_diff)

    async def test_preview_skips_external_symlink_contents(self):
        fixture = self.root / "outside.txt"
        fixture.write_text("outside-marker")
        (self.repo / "link").symlink_to(fixture)
        _, _, diff = await git_ops.collect_git_changes(str(self.repo))
        self.assertNotIn("outside-marker", diff)

    async def test_preview_chinese_filename(self):
        (self.repo / "新增文件.txt").write_text("untracked-marker")
        _, _, diff = await git_ops.collect_git_changes(str(self.repo))
        self.assertIn("untracked-marker", diff)

    async def test_git_probe_failure_does_not_change_execution_mode(self):
        with patch.object(server, "_get_git_toplevel", return_value=None):
            try:
                rec = await server._prepare_task_record(
                    "ok", str(self.repo), use_worktree=True, worktree_name=None, model=None
                )
            except (ValueError, RuntimeError):
                return
        self.assertNotEqual(rec.exec_cwd, str(self.repo))

    async def test_review_snapshot_rejects_edits_and_target_switch(self):
        data = await server.dispatch_to_qoder("write", str(self.repo))
        self.assertEqual(data["status"], "completed")
        wt = Path(data["worktree_path"])
        target = str(self.repo)
        git(self.repo, "switch", "-c", "other")
        result = await server.merge_qoder_worktree(target, data["task_id"])
        self.assertFalse(result["ok"])
        git(self.repo, "switch", "main")
        (wt / "marker").write_text("post-review")
        result = await server.merge_qoder_worktree(target, data["task_id"])
        self.assertFalse(result["ok"])
        self.assertEqual(git(wt, "status", "--short"), "?? marker")
        (wt / "marker").write_text("change")
        result = await server.merge_qoder_worktree(target, data["task_id"])
        self.assertTrue(result["ok"], result)
        self.assertEqual((self.repo / "marker").read_text(), "change")

    async def test_direct_mode_excludes_preexisting_changes(self):
        (self.repo / "pending").write_text("private")
        (self.repo / "extra").write_text("staged")
        git(self.repo, "add", "extra")
        data = await server.dispatch_to_qoder("write", str(self.repo), use_worktree=False)
        self.assertEqual(data["preexisting_files_excluded"], 2)
        self.assertNotIn("private", data["git_diff"])
        self.assertNotIn("staged", data["git_diff"])
        self.assertIn("change", data["git_diff"])

    async def test_force_cleanup_by_path_refuses_live_worker(self):
        job = await server.start_qoder_task("diagnostic", str(self.repo))
        task_id = job["task_id"]
        try:
            for _ in range(100):
                if (jobs.read_job_meta(task_id) or {}).get("child_pid"):
                    break
                await asyncio.sleep(0.01)
            denied = await git_ops.remove_worktree(
                str(self.repo), job["worktree_path"], branch=job["branch"], force=True
            )
            self.assertFalse(denied["ok"], denied)
            self.assertTrue(Path(job["worktree_path"]).is_dir())
        finally:
            await server.cancel_qoder_task(task_id)
        removed = await server.cleanup_qoder_worktree(str(self.repo), task_id, delete_branch=True)
        self.assertTrue(removed["ok"], removed)

    async def test_other_process_cannot_claim_live_tree_even_via_subdirectory(self):
        first = await server.start_qoder_task("hold", str(self.repo))
        wt = Path(first["worktree_path"])
        folder = wt / "nested"
        folder.mkdir()
        try:
            for _ in range(200):
                if (wt / "early").exists():
                    break
                await asyncio.sleep(0.01)
            self.assertTrue((wt / "early").is_file())
            # The file lock must protect the worktree even when another process uses a different job store.
            env = dict(os.environ, LIGONG_RUNS_DIR=str(self.root / "other-runs"))
            other = await asyncio.create_subprocess_exec(
                sys.executable,
                "-m",
                "ligong.cli",
                "run",
                "--no-worktree",
                "--cwd",
                str(folder),
                "write",
                env=env,
                stdout=asyncio.subprocess.PIPE,
            )
            output, _ = await other.communicate()
            self.assertEqual(other.returncode, 1, output)
            self.assertIn("busy", json.loads(output)["error"])
            self.assertFalse((folder / "marker").exists())
            denied = await git_ops.merge_worktree_branch(str(self.repo), str(wt), first["branch"])
            self.assertFalse(denied["ok"])
            self.assertFalse((self.repo / "early").exists())
        finally:
            (self.root / "release").touch()
            result = await server.wait_qoder_task(first["task_id"])
        self.assertEqual(result["status"], "completed", result)
        self.assertIn("late", result["git_diff"])
        merged = await server.merge_qoder_worktree(str(self.repo), first["task_id"])
        self.assertTrue(merged["ok"], merged)
        self.assertEqual((self.repo / "late").read_text(), "last")

    async def test_review_after_edit_pins_new_snapshot_without_spawning(self):
        data = await server.dispatch_to_qoder("write", str(self.repo))
        wt, tid = Path(data["worktree_path"]), data["task_id"]
        (wt / "marker").write_text("review correction")
        original = jobs.read_job_result(tid)
        with patch.dict(os.environ, QODERCLI_BIN="/missing-test-program"):
            args = cli.build_parser().parse_args(["review", tid])
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                self.assertEqual(await cli._cmd_review(args), 0)
        checked = json.loads(buf.getvalue())
        self.assertIn("review correction", checked["git_diff"])
        self.assertNotEqual(checked["review_tree"], data["review_tree"])
        self.assertEqual(jobs.read_job_result(tid), original)
        self.assertEqual(git(wt, "diff", "--cached"), "")
        (wt / "marker").write_text("unreviewed")
        self.assertFalse((await server.merge_qoder_worktree(str(self.repo), tid))["ok"])
        (wt / "marker").write_text("review correction")
        self.assertTrue((await server.merge_qoder_worktree(str(self.repo), tid))["ok"])

    async def test_timeout_needs_review_before_merge_and_keeps_history(self):
        result = await server.dispatch_to_qoder("hold", str(self.repo), idle_timeout_seconds=0.3)
        tid = result["task_id"]
        self.assertEqual(result["status"], "timeout")
        self.assertFalse((await server.merge_qoder_worktree(str(self.repo), tid))["ok"])
        review = await server.review_qoder_worktree(tid)
        self.assertTrue(review["ok"], review)
        self.assertIn("early", review["git_diff"])
        self.assertEqual(review["task_status"], "timeout")
        self.assertEqual(jobs.inspect_job(tid)["status"], "timeout")
        self.assertTrue((await server.merge_qoder_worktree(str(self.repo), tid))["ok"])
        self.assertTrue((self.repo / "early").is_file())
        self.assertFalse((self.repo / "late").exists())

    async def test_finished_resume_invalidates_old_owner(self):
        a = await server.dispatch_to_qoder("write", str(self.repo))
        b = await server.dispatch_to_qoder("done", a["worktree_path"], use_worktree=False)
        self.assertEqual(b["status"], "completed")
        self.assertFalse((await server.review_qoder_worktree(a["task_id"]))["ok"])
        self.assertFalse((await server.merge_qoder_worktree(str(self.repo), a["task_id"]))["ok"])
        self.assertTrue((await server.review_qoder_worktree(b["task_id"]))["ok"])


class TaskReview(IsolatedReview):
    def setUp(self):
        super().setUp()
        self.cwd = self.root / self._testMethodName
        self.cwd.mkdir()

    async def run_stub(self, prompt):
        args = cli.build_parser().parse_args(["run", "--cwd", str(self.cwd), "--no-worktree", prompt])
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            rc = await cli._cmd_run(args)
        return rc, json.loads(buf.getvalue())

    async def test_stream_error_overrides_zero_exit(self):
        rc, data = await self.run_stub("stream-error")
        self.assertEqual((rc, data["status"]), (1, "failed"), data.get("error"))

    async def test_reader_failure_does_not_leave_worker_writing(self):
        _, data = await self.run_stub("oversize")
        (self.cwd / "after-return").touch()
        await asyncio.sleep(0.3)
        self.assertFalse((self.cwd / "unexpected-write").exists(), data.get("error"))

    async def test_timeout_env_reaches_execution(self):
        with patch.dict(os.environ, LIGONG_IDLE_TIMEOUT="17", LIGONG_MAX_RUNTIME="29"):
            _, data = await self.run_stub("ok")
        self.assertEqual((data["idle_timeout_seconds"], data["max_runtime_seconds"]), (17, 29))

    async def test_cancel_before_start_is_terminal(self):
        rec = await server.start_qoder_task("sleep", str(self.cwd), use_worktree=False)
        await server.cancel_qoder_task(rec["task_id"])
        status = await server.wait_qoder_task(rec["task_id"], 1)
        self.assertEqual(status["status"], "cancelled")

    async def test_stop_does_not_target_shared_parent(self):
        args = cli.build_parser().parse_args(["run", "--cwd", str(self.cwd), "--no-worktree", "sleep"])
        sem = asyncio.Semaphore(2)
        tasks = [
            asyncio.create_task(
                cli._run_one_batch_item(
                    {"name": str(i), "prompt": "sleep", "use_worktree": False},
                    i,
                    str(self.cwd),
                    args,
                    sem,
                )
            )
            for i in range(2)
        ]
        try:
            for _ in range(100):
                await asyncio.sleep(0.005)
                ids = [k for k, v in server._TASKS.items() if v.exec_cwd == str(self.cwd)]
                if len(ids) == 2 and all(jobs.read_job_meta(k) for k in ids):
                    break
            self.assertEqual(len(ids), 2)
            self.assertTrue(all(jobs.read_job_meta(k) for k in ids))
            # 只检查发送目标，拦截所有 stop 信号。
            with (
                patch.object(jobs, "is_pid_alive", side_effect=[True, False]),
                patch.object(os, "killpg") as group,
                patch.object(os, "kill") as single,
            ):
                jobs.stop_job(ids[0], grace_seconds=0.01)
            targets = [c.args[0] for c in (*group.call_args_list, *single.call_args_list)]
            self.assertNotIn(os.getpid(), targets)
        finally:
            await asyncio.gather(*tasks)

    async def test_result_not_published_before_diff(self):
        started, release = asyncio.Event(), asyncio.Event()

        async def collect(*args, **kwargs):
            started.set()
            await release.wait()
            return "changed", "stat", "review diff"

        with patch.object(server, "_collect_git_changes", side_effect=collect):
            job = await server.start_qoder_task("ok", str(self.cwd), use_worktree=False)
            try:
                await asyncio.wait_for(started.wait(), 2)
                snapshot = await server.get_qoder_task(job["task_id"])
            finally:
                release.set()
                final = await server.wait_qoder_task(job["task_id"], 2)
        self.assertEqual(final["git_diff"], "review diff")
        self.assertNotEqual(snapshot["status"], "completed")

    async def test_setup_preserves_commented_manual_entry(self):
        config = self.cwd / "config.toml"
        original = '[mcp_servers.ligong] # my server\ncommand = "local"\n'
        config.write_text(original)
        setup.upsert_codex_mcp_toml(config, "fixture", "dummy", "model", "max")
        self.assertEqual(config.read_text(), original)

    async def test_read_only_fails_closed_without_bubblewrap(self):
        with patch("ligong.config.shutil.which", return_value=None):
            data = await server.dispatch_to_qoder("write", str(self.cwd), read_only=True)
        self.assertEqual(data["status"], "failed")
        self.assertIn("bubblewrap", data["error"])
        self.assertFalse((self.cwd / "marker").exists())

    @unittest.skipUnless(shutil.which("bwrap"), "bubblewrap is unavailable")
    async def test_real_read_only_mount(self):
        data = await server.dispatch_to_qoder("write", str(self.cwd), read_only=True)
        if data["status"] == "failed" and "namespace" in data["stderr"]:
            self.skipTest("Host disables user namespaces")
        self.assertFalse((self.cwd / "marker").exists())
        self.assertEqual(data["result"], "denied", data)

    async def test_queued_cancel_and_bad_timeout_do_not_poison_batch(self):
        with patch("ligong.server.MAX_SAFE_WAIT_SECONDS", 0.05):
            # Limit the test to one short running task and one queue slot.
            sem = asyncio.Event()
            real = server._execute_task

            async def delayed(*args, **kwargs):
                await sem.wait()
                await real(*args, **kwargs)

            with patch.object(server, "_execute_task", side_effect=delayed):
                batch = await server.run_qoder_batch(
                    [
                        {"prompt": "ok", "use_worktree": False},
                        {"prompt": "ok", "use_worktree": False},
                        {"prompt": "invalid", "timeout": "bad"},
                    ],
                    str(self.cwd),
                    concurrency=1,
                    wait_seconds=1,
                )
                first, second = batch["task_ids"]
                try:
                    self.assertEqual(batch["results"][2]["status"], "failed")
                    self.assertEqual((await server.cancel_qoder_task(second))["status"], "cancelled")
                    self.assertEqual(jobs.inspect_job(second)["status"], "cancelled")
                finally:
                    sem.set()
                    await server.wait_qoder_task(first)
                self.assertEqual((await server.get_qoder_task(first))["status"], "completed")

    async def test_diagnostics_cannot_reset_idle_timeout(self):
        record = await server._prepare_task_record(
            "diagnostic", str(self.cwd), model=None, use_worktree=False, worktree_name=None
        )
        await server._execute_task(
            record,
            reasoning_effort=None,
            permission_mode="default",
            resume_session_id=None,
            append_system_prompt=None,
            idle_timeout_seconds=0.2,
            timeout_seconds=2,
        )
        self.assertEqual(record.timeout_reason, "idle_timeout")

    async def test_blank_exit_is_not_completed(self):
        rc, data = await self.run_stub("empty")
        self.assertEqual((rc, data["status"]), (1, "failed"))

    async def test_recovery_hint_quoting(self):
        record = server.TaskRecord(
            "q-test",
            "review",
            "repo",
            "work dir",
            progress_file="owner's progress.md",
            last_activity="python -c 'print(1 + 2)'",
        )
        argv = shlex.split(record.build_recovery_hint())
        self.assertEqual(len(argv), 10)
        self.assertEqual(
            argv[:9],
            [
                "ligong",
                "run",
                "--backend",
                "qoder",
                "--permission-mode",
                "bypass_permissions",
                "--cwd",
                "work dir",
                "--no-worktree",
            ],
        )
        self.assertIn(record.last_activity, argv[-1])
        self.assertIn(record.progress_file, argv[-1])

    async def test_limited_listing_skips_finished_result_payloads(self):
        for n in range(50):
            job = jobs.get_job_dir(f"q-{n}")
            jobs.atomic_write_json(job / "meta.json", {"status": "completed", "started_at": n})
            jobs.atomic_write_json(job / "result.json", {"status": "completed", "git_diff": "x" * 500})
        with patch.object(jobs, "read_job_result", side_effect=AssertionError("read full result")):
            self.assertEqual(len(jobs.list_jobs(limit=5)), 5)

    async def test_stop_only_selected_task_and_keep_sibling(self):
        first = await server.start_qoder_task("diagnostic", str(self.cwd), use_worktree=False)
        second = await server.start_qoder_task("sleep", str(self.cwd), use_worktree=False)
        a, b = first["task_id"], second["task_id"]
        for _ in range(100):
            if (jobs.read_job_meta(a) or {}).get("child_pid"):
                break
            await asyncio.sleep(0.01)
        self.assertEqual(jobs.stop_job(a)["status"], "stopping")
        await asyncio.gather(server.wait_qoder_task(a), server.wait_qoder_task(b))
        self.assertEqual(jobs.read_job_result(a)["status"], "cancelled")
        self.assertEqual(jobs.read_job_result(b)["status"], "completed")
        self.assertEqual(jobs.active_jobs(), [])

    async def test_invalid_toml_does_not_touch_existing_files(self):
        config = self.cwd / ".codex" / "config.toml"
        config.parent.mkdir()
        config.write_text("[unfinished\n")
        with self.assertRaises(ValueError):
            setup.setup_brain("codex", with_mcp=True, home_dir=self.cwd)
        self.assertEqual(config.read_text(), "[unfinished\n")
        self.assertFalse((config.parent / "AGENTS.md").exists())

    async def test_env_and_explicit_zero_across_adapters(self):
        with patch.dict(os.environ, LIGONG_IDLE_TIMEOUT="17", LIGONG_MAX_RUNTIME="29"):
            parser = cli.build_parser()
            for command in ("run", "start", "batch"):
                extra = ["--tasks-file", "sample"] if command == "batch" else []
                args = parser.parse_args([command, "--cwd", str(self.cwd), *extra])
                self.assertEqual((args.idle_timeout, args.timeout), (17, 29))
            data = await server.dispatch_to_qoder("ok", str(self.cwd), use_worktree=False)
            self.assertEqual((data["idle_timeout_seconds"], data["max_runtime_seconds"]), (17, 29))
            batch = await server.run_qoder_batch(
                [{"prompt": "ok", "idle_timeout": 0, "use_worktree": False}],
                str(self.cwd),
                timeout_seconds=0,
            )
            data = await server.get_qoder_task(batch["task_ids"][0])
            self.assertEqual((data["idle_timeout_seconds"], data["max_runtime_seconds"]), (0, 0))

    async def test_trace_opt_out_and_private_files(self):
        with patch.dict(os.environ, LIGONG_TRACE="0"):
            rc, data = await self.run_stub("fixture-prompt")
        self.assertEqual(rc, 0)
        self.assertNotIn("fixture-prompt", Path(data["progress_file"]).read_text())
        self.assertEqual(Path(data["job_dir"]).stat().st_mode & 0o077, 0)
        self.assertEqual(Path(data["result_file"]).stat().st_mode & 0o077, 0)

    async def test_stats_spanning_cutoff(self):
        import time
        from datetime import datetime, timezone

        from ligong.stats import summarize_brain_transcripts, summarize_codex_sessions

        sessions = self.cwd / "sessions"
        sessions.mkdir()
        transcript = self.cwd / "brain" / "sample" / ".system_generated" / "logs"
        transcript.mkdir(parents=True)
        codex_lines = []
        brain_lines = []
        for age, total in ((9, 100), (0, 105)):
            stamp = datetime.fromtimestamp(time.time() - age * 86400, timezone.utc).isoformat()
            for payload in (
                {"type": "task_complete"},
                {"type": "token_count", "info": {"total_token_usage": {"total_tokens": total}}},
            ):
                codex_lines.append(
                    json.dumps({"timestamp": stamp, "type": "event_msg", "payload": payload})
                )
            brain_lines.append(
                json.dumps({"timestamp": stamp, "type": "USER_INPUT", "content": "example"})
            )
        (sessions / "session.jsonl").write_text("\n".join(codex_lines))
        (transcript / "transcript.jsonl").write_text("\n".join(brain_lines))
        codex = summarize_codex_sessions(sessions, days=1)
        self.assertEqual((codex["total_tokens"], codex["tasks_completed"]), (5, 1))
        self.assertEqual(summarize_brain_transcripts(self.cwd / "brain", days=1)["user_messages"], 1)

    async def test_prune_only_expired_completed_records_after_explicit_apply(self):
        def make_job(task, state, **extra):
            folder = jobs.get_job_dir(task)
            data = {"status": state, "task_id": task, "finished_at": 123, **extra}
            for filename in ("meta.json", "result.json"):
                jobs.atomic_write_json(folder / filename, data)
                os.utime(folder / filename, (123, 123))
            return folder

        old = make_job("q-00000001", "completed")
        failed = make_job("q-00000002", "failed")
        live = make_job("q-00000003", "running")
        worktree = make_job("q-00000004", "completed", worktree_path=str(self.cwd))
        custom = make_job("q-00000005", "completed")
        (custom / "notes").write_text("keep")
        self.assertEqual(jobs.prune_jobs(30)["task_ids"], [old.name])
        self.assertTrue(old.is_dir())
        self.assertEqual(jobs.prune_jobs(30, apply=True)["task_ids"], [old.name])
        self.assertFalse(old.exists())
        for kept in (failed, live, worktree, custom):
            self.assertTrue((kept / "result.json").exists())

    async def test_manual_quoted_toml_table_is_preserved(self):
        cfg = self.cwd / "config.toml"
        original = '[mcp_servers."ligong"]\ncommand = "local"\n'
        cfg.write_text(original)
        result = setup.upsert_codex_mcp_toml(cfg, "other", "dummy", "model", "max")
        self.assertEqual(result["action"], "skipped")
        self.assertEqual(cfg.read_text(), original)

    async def test_stream_json_requires_result_with_payload(self):
        for prompt in ("banner", "no-payload"):
            rc, data = await self.run_stub(prompt)
            self.assertEqual((rc, data["status"]), (1, "failed"), data)
            self.assertIn("result", data["error"])

    @unittest.skipUnless(shutil.which("bwrap"), "bubblewrap is unavailable")
    async def test_private_home_tmp_and_explicit_report_directory(self):
        output = self.root / "reports"
        (self.root / ".qoder").mkdir()
        (self.root / ".qoder/settings.json").write_text("{}")
        (self.cwd / "input.txt").write_text("test")
        result = await server.dispatch_to_qoder(
            "sandbox", str(self.cwd), read_only=True, output_dir=str(output)
        )
        if result["status"] == "failed" and "namespace" in result["stderr"]:
            self.skipTest("Host disables user namespaces")
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual((output / "report.txt").read_text(), "done")
        self.assertEqual((self.cwd / "input.txt").read_text(), "test")
        self.assertFalse((self.root / ".qoder/logs/fixture.tmp").exists())
        self.assertFalse((self.root / ".config/fixture.tmp").exists())
        self.assertTrue(result["read_only"])
        self.assertIsNone(result.get("worktree_path"))

    @unittest.skipUnless(shutil.which("bwrap"), "bubblewrap is unavailable")
    async def test_output_must_be_empty_and_outside_project(self):
        unsafe = self.cwd / "nested"
        link = self.root / "link"
        link.symlink_to(self.cwd)
        for destination in (unsafe, link / "reports", self.root):
            result = await server.dispatch_to_qoder(
                "write", str(self.cwd), read_only=True, output_dir=str(destination)
            )
            self.assertEqual(result["status"], "failed", result)
            self.assertIn("--output-dir", result["error"])
        self.assertFalse(unsafe.exists())
        self.assertFalse((self.cwd / "reports").exists())

    async def test_force_refuses_shared_worker_without_sending_stop_request(self):
        tid = "q-00000005"
        job = jobs.get_job_dir(tid)
        jobs.atomic_write_json(
            job / "meta.json", {"task_id": tid, "pid": os.getpid(), "detached": False}
        )
        self.assertFalse(jobs.stop_job(tid, force=True)["ok"])
        self.assertFalse((job / "stop.request").exists())

    @unittest.skipUnless(sys.platform == "linux", "requires Linux pidfds")
    def test_force_verifies_worker_token_and_job_before_signalling(self):
        from ligong.processes import process_token

        tid = "q-00000006"
        job = jobs.get_job_dir(tid)
        with subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(5)"], start_new_session=True
        ) as unrelated:
            try:
                for token in ("stale", process_token(unrelated.pid)):
                    jobs.atomic_write_json(
                        job / "meta.json",
                        {
                            "task_id": tid,
                            "worker_pid": unrelated.pid,
                            "worker_token": token,
                            "detached": True,
                            "status": "running",
                        },
                    )
                    res = jobs.stop_job(tid, grace_seconds=0, force=True)
                    self.assertFalse(res["ok"], res)
                    self.assertIsNone(unrelated.poll())
            finally:
                unrelated.terminate()

    @unittest.skipUnless(sys.platform == "linux", "requires Linux pidfds")
    def test_force_recovers_a_worker_blocked_before_run_process(self):
        from ligong.processes import process_token

        tid = "q-00000007"
        job = jobs.get_job_dir(tid)
        job.mkdir(parents=True)
        # Simulate a blocked read before the event loop can process stop.request.
        os.mkfifo(job / "request.json")
        with subprocess.Popen(
            [sys.executable, "-m", "ligong.cli", "_worker", "--job-dir", str(job)],
            start_new_session=True,
        ) as worker:
            try:
                jobs.atomic_write_json(
                    job / "meta.json",
                    {
                        "task_id": tid,
                        "worker_pid": worker.pid,
                        "worker_token": process_token(worker.pid),
                        "detached": True,
                        "status": "running",
                    },
                )
                pending = jobs.stop_job(tid, grace_seconds=0.1)
                self.assertEqual(pending["status"], "stopping")
                result = jobs.stop_job(tid, grace_seconds=0.05, force=True)
                self.assertTrue(result.get("forced"), result)
                self.assertEqual(worker.wait(timeout=3), -9)
                self.assertEqual(jobs.inspect_job(tid)["status"], "cancelled")
            finally:
                if worker.poll() is None:
                    worker.kill()

    @unittest.skipUnless(sys.platform == "linux", "requires Linux pidfds")
    def test_force_stops_worker_and_its_separate_child_session(self):
        import signal
        import time

        tid = "q-00000008"
        job = jobs.get_job_dir(tid)
        jobs.atomic_write_json(
            job / "request.json",
            {"task_id": tid, "prompt": "hold", "cwd": str(self.cwd), "use_worktree": False},
        )
        with subprocess.Popen(
            [sys.executable, "-m", "ligong.cli", "_worker", "--job-dir", str(job)],
            start_new_session=True,
        ) as worker:
            try:
                for _ in range(200):
                    if (self.cwd / "early").exists():
                        break
                    time.sleep(0.01)
                self.assertTrue((self.cwd / "early").is_file())
                child = jobs.read_job_meta(tid)["child_pid"]
                self.assertEqual(os.getsid(child), child)
                worker.send_signal(signal.SIGSTOP)
                result = jobs.stop_job(tid, grace_seconds=0.05, force=True)
                self.assertTrue(result.get("forced"), result)
                self.assertEqual(worker.wait(timeout=3), -signal.SIGKILL)
                self.assertNotIn(tid, jobs.active_jobs())
                self.assertEqual(jobs.read_job_result(tid)["termination_method"], "sigkill")
                (self.root / "release").touch()
                time.sleep(0.1)
                self.assertFalse((self.cwd / "late").exists())
            finally:
                (self.root / "release").touch()
                if worker.poll() is None:
                    worker.kill()
