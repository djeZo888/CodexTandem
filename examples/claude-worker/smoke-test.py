#!/usr/bin/env python3
"""Exercise the worker runner without signing in or calling a model."""

from contextlib import redirect_stderr, redirect_stdout
import fcntl
import io
import json
import os
from pathlib import Path
import plistlib
import runpy
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


RUNNER = Path(__file__).with_name("run-claude-worker").resolve()
FAKE_CLAUDE = r'''#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys
import time

mode = os.environ.get("FAKE_CLAUDE_MODE", "ok")
assert "ANTHROPIC_API_KEY" not in os.environ
assert "CLAUDE_CODE_OAUTH_TOKEN" not in os.environ
if sys.argv[1:] == ["auth", "status"]:
    if mode == "logged_out":
        sys.exit(1)
    method = "api_key" if mode == "wrong_login" else "claude.ai"
    print(json.dumps({"loggedIn": True, "authMethod": method}))
    sys.exit(0)

args = sys.argv[1:]
assert args[args.index("--model") + 1] == "claude-opus-5-5"
assert args[args.index("--effort") + 1] == os.environ["CLAUDE_CODE_EFFORT_LEVEL"]
assert args[args.index("--permission-mode") + 1] == "dontAsk"
assert args[args.index("--setting-sources") + 1] == ""
assert "--safe-mode" in args and "--strict-mcp-config" in args
assert "--bare" not in args and "--dangerously-skip-permissions" not in args
settings = json.loads(args[args.index("--settings") + 1])
assert settings["switchModelsOnFlag"] is False
if mode == "allow_command":
    assert settings["permissions"]["allow"] == ["Edit", "Bash(python3 -m unittest)"]
    assert settings["sandbox"]["failIfUnavailable"] is True
    assert settings["sandbox"]["allowUnsandboxedCommands"] is False
    assert settings["sandbox"]["autoAllowBashIfSandboxed"] is False
    assert "Bash" in args[args.index("--tools") + 1].split(",")
else:
    assert "Bash" not in args[args.index("--tools") + 1].split(",")

assert sys.stdin.read() == "Change the fixture.\n"
print('{"type":"system","subtype":"init"}', flush=True)
if mode == "timeout":
    time.sleep(20)
if mode == "exit_nonzero":
    print("fixture failure", file=sys.stderr)
    sys.exit(42)

usage = {"claude-opus-5-5": {}}
if mode == "no_model":
    usage = {}
if mode == "other_model":
    usage["claude-sonnet-5-5"] = {}
Path("fixture.txt").write_text("Edited by test fixture.\n")
print(json.dumps({"type":"result", "subtype":"success", "is_error":False,
                  "modelUsage":usage, "session_id":"test-session", "result":"Edited the fixture."}))
'''


class WorkerSmokeTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.checkout = root / "task checkout"
        self.checkout.mkdir()
        (self.checkout / "fixture.txt").write_text("Original.\n")
        self.git("init", "-q")
        self.git("add", "fixture.txt")
        self.git("-c", "user.name=Worker test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "fixture")
        self.base = self.git("rev-parse", "HEAD")
        self.log = root / "run log"
        self.cli = root / "fake-claude"
        self.cli.write_text(FAKE_CLAUDE)
        self.cli.chmod(0o700)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.checkout), *args], text=True).strip()

    def run_worker(self, *args, mode="ok", brief="Change the fixture.\n"):
        env = dict(os.environ, CLAUDE_WORKER_BIN=str(self.cli), FAKE_CLAUDE_MODE=mode,
                   ANTHROPIC_API_KEY="unused-test-fixture", CLAUDE_CODE_OAUTH_TOKEN="unused-test-fixture")
        return subprocess.run([str(RUNNER), "--checkout", str(self.checkout), "--base", self.base,
                               "--run-dir", str(self.log), *args], input=brief, env=env,
                              capture_output=True, text=True, timeout=15)

    def receipt(self, run, status, native_exit):
        self.assertEqual(run.returncode, status, run.stderr or run.stdout)
        receipt = json.loads(run.stdout)
        self.assertEqual(receipt, json.loads((self.log / "receipt.json").read_text()))
        self.assertEqual(receipt["wrapper_exit"], status)
        self.assertEqual(receipt["native_exit"], native_exit)
        return receipt

    def test_edit_with_a_bounded_command(self):
        run = self.run_worker("--allow-command", "python3 -m unittest", mode="allow_command")
        receipt = self.receipt(run, 0, 0)
        self.assertEqual(receipt["reported_models"], ["claude-opus-5-5"])
        self.assertEqual(receipt["requested_effort"], "xhigh")
        self.assertTrue(receipt["process_group_absent"])
        self.assertEqual(receipt["session_id"], "test-session")
        self.assertEqual((self.log / "final.md").read_text(), "Edited the fixture.\n")
        self.assertEqual((self.checkout / "fixture.txt").read_text(), "Edited by test fixture.\n")

    def test_reject_bad_preflight(self):
        run = self.run_worker(brief="\n")
        self.assertEqual(run.returncode, 2, run.stderr)
        run = self.run_worker("--allow-command", "python3 *")
        self.assertEqual(run.returncode, 2, run.stderr)
        run = self.run_worker("--base", "a" * 40)
        self.assertEqual(run.returncode, 3, run.stderr)
        (self.checkout / "untracked").touch()
        run = self.run_worker()
        self.assertEqual(run.returncode, 3, run.stderr)
        self.assertFalse(self.log.exists())

    def test_requires_existing_login(self):
        receipt = self.receipt(self.run_worker(mode="logged_out"), 4, None)
        self.assertEqual(receipt["auth_exit"], 1)
        self.assertFalse((self.log / "events.jsonl").exists())

    def test_requires_claude_subscription_login(self):
        self.receipt(self.run_worker(mode="wrong_login"), 4, None)
        self.assertFalse((self.log / "events.jsonl").exists())

    def test_checkout_is_locked_by_active_run(self):
        path = self.checkout / self.git("rev-parse", "--git-path", "codextandem-claude-worker.lock")
        with path.open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            run = self.run_worker()
        self.assertEqual(run.returncode, 3, run.stderr)
        self.assertIn("already holds this checkout", run.stderr)

    def test_missing_model_evidence(self):
        receipt = self.receipt(self.run_worker(mode="no_model"), 7, 0)
        self.assertEqual(receipt["reported_models"], [])
        self.assertTrue((self.log / "result.json").is_file())

    def test_other_model_evidence(self):
        receipt = self.receipt(self.run_worker(mode="other_model"), 7, 0)
        self.assertIn("claude-sonnet-5-5", receipt["reported_models"])

    def test_keeps_native_failure(self):
        self.receipt(self.run_worker(mode="exit_nonzero"), 6, 42)
        self.assertEqual((self.log / "stderr.log").read_text(), "fixture failure\n")

    def test_timeout_keeps_partial_stream(self):
        run = self.run_worker("--timeout", "1", mode="timeout")
        receipt = self.receipt(run, 124, -15)
        self.assertTrue(receipt["process_group_absent"])
        self.assertIn('"subtype":"init"', (self.log / "events.jsonl").read_text())

    def run_desktop_worker(self, base):
        run_desktop = runpy.run_path(str(RUNNER))["run_desktop"]
        args = SimpleNamespace(base=base, effort="xhigh", timeout=5, allow_command=[])
        calls = []
        registered = None

        def fake_launchctl(action, *params):
            nonlocal registered
            calls.append(action)
            if action == "bootstrap":
                domain, plist = params
                self.assertEqual(domain, "gui/501")
                job = plistlib.loads(Path(plist).read_bytes())
                registered = f"{domain}/{job['Label']}"
                self.assertTrue(job["RunAtLoad"])
                env = dict(os.environ, CLAUDE_WORKER_BIN=str(self.cli), FAKE_CLAUDE_MODE="ok")
                env.update(job["EnvironmentVariables"])
                with open(job["StandardInPath"], "rb") as brief, \
                     open(job["StandardOutPath"], "wb") as out, open(job["StandardErrorPath"], "wb") as err:
                    subprocess.run(job["ProgramArguments"], stdin=brief, stdout=out, stderr=err, env=env, timeout=10)
                return subprocess.CompletedProcess(params, 0)
            if action == "bootout":
                self.assertEqual(params, (registered,))
                registered = None
                return subprocess.CompletedProcess(params, 0)
            self.assertEqual(action, "print")
            return subprocess.CompletedProcess(params, 0 if params == (registered,) else 113)

        stdout, stderr = (io.TextIOWrapper(io.BytesIO(), encoding="utf-8") for _ in range(2))
        with patch.dict(run_desktop.__globals__, desktop_domain=lambda: "gui/501", launchctl=fake_launchctl), \
             redirect_stdout(stdout), redirect_stderr(stderr):
            status = run_desktop(args, self.checkout, self.log, b"Change the fixture.\n")
        self.assertEqual(calls, ["bootstrap", "bootout", "print"])
        self.assertIsNone(registered)
        self.assertEqual(list(self.log.parent.glob(".claude-desktop-*")), [])
        return status, stdout.buffer.getvalue().decode(), stderr.buffer.getvalue().decode()

    def test_desktop_session_preserves_worker_result(self):
        status, stdout, stderr = self.run_desktop_worker(self.base)
        self.assertEqual(status, 0, stderr)
        result = json.loads(stdout)
        self.assertEqual(result["requested_effort"], "xhigh")
        self.assertEqual(result["wrapper_exit"], 0)
        self.assertEqual((self.checkout / "fixture.txt").read_text(), "Edited by test fixture.\n")

    def test_desktop_session_preserves_preflight_failure(self):
        status, stdout, stderr = self.run_desktop_worker("a" * 40)
        self.assertEqual(status, 3)
        self.assertEqual(stdout, "")
        self.assertIn("checkout HEAD differs from --base", stderr)
        self.assertFalse(self.log.exists())


if __name__ == "__main__":
    unittest.main()
