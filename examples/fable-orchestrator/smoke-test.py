#!/usr/bin/env python3
"""Verify Fable orchestration without calling either model or connecting to a worker."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ORCHESTRATE = Path(__file__).with_name("orchestrate-fable").resolve()
TASK = "Fix the inventory count. Only change inventory.py and run the approved test."
SSH_HOST = "fixture-worker"
CHECKOUT = "/Users/worker/owner's fixture"
RUN_DIR = "/Users/worker/runner logs/new"
BASE = "a" * 40

FAKE_TOOL = r'''#!/usr/bin/env python3
import hashlib
import json
import os
from pathlib import Path
import shlex
import sys

args = sys.argv[1:]
tool = Path(sys.argv[0]).name
mode = os.environ.get("TEST_MODE", "success")

def option(name):
    return args[args.index(name) + 1]

def log(*data):
    with Path(os.environ["CALL_LOG"]).open("a") as stream:
        stream.write(json.dumps(data) + "\n")

if tool == "claude" and args == ["auth", "status"]:
    log("auth")
    print(json.dumps({"loggedIn": mode != "not_signed_in", "authMethod": "claude.ai"}))
    sys.exit(0)

prompt = sys.stdin.read()
if tool == "claude":
    directory = Path.cwd().parent
    log("direct", option("--effort"), prompt)
    assert args[0] == "-p" and option("--model") == "claude-fable-5-2"
    assert option("--tools") == ""
    assert option("--allowedTools") == "mcp__tandem__delegate_opus"
    assert option("--permission-mode") == "dontAsk"
    assert option("--permission-prompts") == "none"
    assert "--restricted" in args and "--strict-mcp-config" in args
    assert "--no-chrome" in args and "--no-session-persistence" in args
    assert option("--output-format") == "stream-json"
    settings = json.loads(option("--settings"))
    assert settings["disableAllHooks"] is True and settings["switchModelsOnFlag"] is False
    assert os.environ["ENABLE_CLAUDEAI_MCP_SERVERS"] == "false"
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in os.environ and "ANTHROPIC_API_KEY" not in os.environ

    mcp = json.loads(option("--mcp-config"))
    assert set(mcp) == {"mcpServers"} and set(mcp["mcpServers"]) == {"tandem"}
    server = mcp["mcpServers"]["tandem"]
    assert set(server) == {"type", "command", "args"}
    assert server["type"] == "stdio" and Path(server["command"]).is_absolute()
    script, workdir = server["args"]
    assert Path(script).is_file() and Path(script).name == "opus-dispatch-mcp.py"
    assert Path(workdir) == directory
    scope = json.loads((directory / "dispatch-config.json").read_text())
    assert scope == {
        "worker": "fixture-worker", "checkout": "/Users/worker/owner's fixture",
        "base": "a" * 40, "run_dir": "/Users/worker/runner logs/new",
        "effort": "high" if mode == "direct_overrides" else "xhigh",
        "timeout": 1800, "desktop_session": True,
        "allow_command": ["/usr/bin/python3 -m unittest"],
    }

    if mode != "stop":
        (directory / "opus-dispatch.started").touch()
        if mode != "missing_outcome":
            outcome = {"status": "failed" if mode == "failed_outcome" else "verified"}
            (directory / "opus-dispatch.json").write_text(json.dumps(outcome))
    model = "claude-opus-5-5" if mode == "other_model" else "claude-fable-5-2"
    print(json.dumps({"type": "system", "subtype": "init"}))
    print(json.dumps({"type": "result", "is_error": False, "modelUsage": {model: {}},
                      "result": "Fixture Fable response."}))
    sys.exit(0)

if tool == "consult":
    stage = option("--topic")
    log(stage, option("--effort"), prompt)
    assert option("--strict-model") == "1"
    assert "--no-tools" in args
    assert Path(os.environ["CONSULT_ROLE_FILE"]).name == "orchestrator-role.md"
    assert "CONSULT_SAFE_MODE" not in os.environ
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in os.environ
    if stage == "orchestration-review":
        assert '"untrusted_worker_report"' in prompt
        assert '"process_group_absent": true' in prompt
        assert "Fixture worker result." in prompt
        print("Review: check the implementation against the authorized task.")
    elif mode == "stop":
        print(json.dumps({"decision": "stop", "reason": "The input needs clarification."}))
    elif mode == "bad_plan":
        print(json.dumps({"decision": "dispatch", "brief": "Run it", "worker": "other-host"}))
    else:
        print(json.dumps({"decision": "dispatch", "brief": "Implement the authorized fixture change."}))
    sys.exit(0)

assert "--" in args and "StrictHostKeyChecking=yes" in args and "ForwardAgent=no" in args
assert args[-2] == "fixture-worker"
remote = shlex.split(args[-1])
if remote[0] == "/bin/cat":
    log("fetch", remote)
    assert remote[1:] == ["/Users/worker/runner logs/new/final.md"]
    print("Fixture worker result.")
    sys.exit(0)

assert remote[0] == "$HOME/.local/bin/run-claude-worker"
log("opus", remote, prompt)
args = remote
if mode == "ssh_failure":
    print("fixture remote failure", file=sys.stderr)
    sys.exit(255)

model = "claude-opus-5-5"
print(json.dumps({
    "checkout": option("--checkout"), "run_dir": option("--run-dir"), "base": option("--base"),
    "brief_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
    "requested_model": model, "requested_effort": option("--effort"), "reported_models": [model],
    "native_exit": 0, "wrapper_exit": 0, "process_group_absent": mode != "bad_receipt",
}))
'''


class OrchestrationTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.evidence = root / "evidence"
        self.calls = root / "call-log.jsonl"
        consult = root / "consult"
        consult.write_text(FAKE_TOOL, encoding="utf-8")
        consult.chmod(0o700)
        (root / "ssh").symlink_to(consult.name)
        claude = root / "claude"
        claude.symlink_to(consult.name)
        self.env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ["PATH"],
                        FABLE_ORCHESTRATOR_CONSULT_BIN=str(consult),
                        FABLE_ORCHESTRATOR_CLAUDE_BIN=str(claude), CALL_LOG=str(self.calls),
                        CONSULT_SAFE_MODE="0", CLAUDE_CODE_OAUTH_TOKEN="unused-test-fixture",
                        ANTHROPIC_API_KEY="unused-test-fixture")

    def orchestrate(self, *options, mode="success"):
        command = [
            str(ORCHESTRATE), "--worker", SSH_HOST, "--checkout", CHECKOUT,
            "--base", BASE, "--run-dir", RUN_DIR, "--evidence-dir", str(self.evidence),
            "--desktop-session", "--allow-command", "/usr/bin/python3 -m unittest", *options,
        ]
        return subprocess.run(command, env=dict(self.env, TEST_MODE=mode), input=TASK,
                              text=True, capture_output=True, timeout=15)

    def logged_calls(self):
        return [json.loads(line) for line in self.calls.read_text(encoding="utf-8").splitlines()]

    def test_plans_dispatches_once_and_reviews(self):
        result = self.orchestrate()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "reviewed")
        plan, opus, fetch, review = self.logged_calls()
        self.assertEqual([call[0] for call in (plan, opus, fetch, review)],
                         ["orchestration-plan", "opus", "fetch", "orchestration-review"])
        self.assertEqual(plan[1], "xhigh")
        self.assertEqual(review[1], "xhigh")
        self.assertIn(TASK, plan[2])
        self.assertEqual(opus[1], [
            "$HOME/.local/bin/run-claude-worker", "--checkout", CHECKOUT, "--base", BASE,
            "--run-dir", RUN_DIR, "--effort", "xhigh", "--timeout", "1800", "--desktop-session",
            "--allow-command", "/usr/bin/python3 -m unittest",
        ])
        self.assertTrue(opus[2].startswith(f"# Approved task contract\n\n{TASK}\n"))
        self.assertIn("Implement the authorized fixture change.", opus[2])
        self.assertTrue((self.evidence / "review.md").read_text().startswith("Review:"))

    def test_respects_explicit_effort_overrides(self):
        result = self.orchestrate("--effort", "high", "--fable-effort", "medium")
        self.assertEqual(result.returncode, 0, result.stderr)
        plan, opus, _, review = self.logged_calls()
        self.assertEqual((plan[1], review[1]), ("medium", "medium"))
        self.assertEqual(opus[1][opus[1].index("--effort") + 1], "high")

    def test_fable_can_stop_instead_of_dispatch(self):
        result = self.orchestrate(mode="stop")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "stopped")
        self.assertEqual([entry[0] for entry in self.logged_calls()], ["orchestration-plan"])

    def test_rejects_plan_that_tries_to_change_worker(self):
        result = self.orchestrate(mode="bad_plan")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual([entry[0] for entry in self.logged_calls()], ["orchestration-plan"])

    def test_does_not_review_unverified_receipt(self):
        result = self.orchestrate(mode="bad_receipt")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual([entry[0] for entry in self.logged_calls()], ["orchestration-plan", "opus"])
        self.assertTrue((self.evidence / "opus.stdout").is_file())

    def test_preserves_ssh_failure_without_retry(self):
        result = self.orchestrate(mode="ssh_failure")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual([entry[0] for entry in self.logged_calls()], ["orchestration-plan", "opus"])
        self.assertEqual((self.evidence / "opus.exit").read_text(), "255\n")
        self.assertIn("fixture remote failure", (self.evidence / "opus.stderr").read_text())

    def test_direct_fable_can_stop_without_dispatch(self):
        result = self.orchestrate("--direct", mode="stop")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            "mode": "direct", "status": "stopped", "evidence_dir": str(self.evidence.resolve()),
            "reason": "Fixture Fable response.",
        })
        self.assertEqual(self.logged_calls(), [["auth"], ["direct", "xhigh", TASK]])
        self.assertFalse((self.evidence / "opus-dispatch.started").exists())
        self.assertFalse((self.evidence / "review.md").exists())

    def test_direct_reviews_verified_worker_outcome(self):
        result = self.orchestrate("--direct", "--effort", "high", "--fable-effort", "medium",
                                  mode="direct_overrides")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "reviewed")
        self.assertEqual(self.logged_calls(), [["auth"], ["direct", "medium", TASK]])
        self.assertEqual((self.evidence / "review.md").read_text(), "Fixture Fable response.\n")

    def test_direct_rejects_worker_outcome_without_verification(self):
        for mode, error in (("missing_outcome", "without a verified outcome"),
                            ("failed_outcome", "did not verify")):
            with self.subTest(mode=mode):
                self.evidence = self.evidence.parent / mode
                result = self.orchestrate("--direct", mode=mode)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)
                self.assertTrue((self.evidence / "opus-dispatch.started").is_file())
                self.assertFalse((self.evidence / "review.md").exists())

    def test_direct_rejects_response_from_another_model(self):
        result = self.orchestrate("--direct", mode="other_model")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("did not verify a successful Fable 5.2 response", result.stderr)
        self.assertTrue((self.evidence / "opus-dispatch.json").is_file())
        self.assertFalse((self.evidence / "review.md").exists())

    def test_direct_requires_native_claude_login(self):
        result = self.orchestrate("--direct", mode="not_signed_in")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("sign in to the native Claude CLI", result.stderr)
        self.assertEqual(self.logged_calls(), [["auth"]])
        self.assertFalse((self.evidence / "dispatch-config.json").exists())


if __name__ == "__main__":
    unittest.main()
