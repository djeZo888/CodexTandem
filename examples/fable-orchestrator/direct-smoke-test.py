#!/usr/bin/env python3
"""Verify the direct Fable MCP tool without model calls or an SSH connection."""

import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest


HERE = Path(__file__).resolve().parent
FAKE_SSH = runpy.run_path(str(HERE / "smoke-test.py"))["FAKE_TOOL"]
CONTRACT = "Fix the inventory count. Only change inventory.py and run the approved test."
PROPOSED = "Update the inventory row count and run the approved regression test."
BASE = "a" * 40
CHECKOUT = "/Users/worker/owner's fixture"
RUN_DIR = "/Users/worker/runner logs/new"


def request(request_id, kind, **params):
    return {"jsonrpc": "2.0", "id": request_id, "method": kind, "params": params}


def delegation(request_id, **arguments):
    return request(request_id, "tools/call", name="delegate_opus", arguments=arguments)


class DirectDispatchTest(unittest.TestCase):
    def setUp(self):
        private = tempfile.TemporaryDirectory()
        self.addCleanup(private.cleanup)
        root = Path(private.name)
        self.evidence = root / "evidence"
        self.evidence.mkdir(mode=0o700)
        self.calls = root / "ssh-calls.jsonl"
        ssh = root / "ssh"
        ssh.write_text(FAKE_SSH, encoding="utf-8")
        ssh.chmod(0o700)
        self.env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ["PATH"], CALL_LOG=str(self.calls))
        (self.evidence / "authorized-task.md").write_text(CONTRACT, encoding="utf-8")
        self.configuration = {
            "worker": "fixture-worker", "checkout": CHECKOUT, "run_dir": RUN_DIR, "base": BASE,
            "effort": "xhigh", "timeout": 1800, "desktop_session": True,
            "allow_command": ["/usr/bin/python3 -m unittest"],
        }
        self.config_path = self.evidence / "dispatch-config.json"
        self.config_path.write_text(json.dumps(self.configuration), encoding="utf-8")

    def run_mcp(self, *requests, mode="success", initialize=True):
        frames = [
            request(0, "initialize", protocolVersion="2025-11-25"),
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
        ] if initialize else []
        frames.extend(requests)
        return subprocess.run(
            [sys.executable, str(HERE / "opus-dispatch-mcp.py"), str(self.evidence)],
            env=dict(self.env, TEST_MODE=mode), input="".join(json.dumps(frame) + "\n" for frame in frames),
            text=True, capture_output=True, timeout=15,
        )

    def responses(self, process):
        self.assertEqual(process.returncode, 0, process.stderr)
        return {item["id"]: item for item in map(json.loads, process.stdout.splitlines())}

    def calls_made(self):
        if not self.calls.exists():
            return []
        return [json.loads(line) for line in self.calls.read_text(encoding="utf-8").splitlines()]

    def assert_tool(self, response, status, *, error):
        result = response["result"]
        self.assertEqual(result["isError"], error)
        content = json.loads(result["content"][0]["text"])
        self.assertEqual(content["status"], status)
        return content

    def test_lists_and_invokes_only_the_configured_worker(self):
        responses = self.responses(self.run_mcp(request(1, "tools/list"), delegation(2, brief=PROPOSED)))
        self.assertEqual(responses[0]["result"]["protocolVersion"], "2025-11-25")
        tools = responses[1]["result"]["tools"]
        self.assertEqual([tool["name"] for tool in tools], ["delegate_opus"])
        self.assertFalse(tools[0]["inputSchema"]["additionalProperties"])
        outcome = self.assert_tool(responses[2], "verified", error=False)
        self.assertTrue(outcome["verified_execution"]["process_group_absent"])
        self.assertEqual(outcome["untrusted_worker_report"].strip(), "Fixture worker result.")
        dispatch, fetch = self.calls_made()
        self.assertEqual(dispatch[1], [
            "$HOME/.local/bin/run-claude-worker", "--checkout", CHECKOUT, "--base", BASE,
            "--run-dir", RUN_DIR, "--effort", "xhigh", "--timeout", "1800", "--desktop-session",
            "--allow-command", "/usr/bin/python3 -m unittest",
        ])
        self.assertTrue(dispatch[2].startswith(f"# Approved task contract\n\n{CONTRACT}\n"))
        self.assertIn(PROPOSED, dispatch[2])
        self.assertEqual(fetch[1], ["/bin/cat", RUN_DIR + "/final.md"])
        self.assertEqual(json.loads((self.evidence / "opus-dispatch.json").read_text())["status"], "verified")

    def test_rejects_worker_override_and_honors_no_dispatch(self):
        result = self.responses(self.run_mcp(delegation(1, brief=PROPOSED, worker="other-worker")))
        self.assert_tool(result[1], "rejected", error=True)
        self.assertFalse((self.evidence / "opus-dispatch.started").exists())
        self.assertFalse(self.calls_made())

    def test_refresh_or_repeat_cannot_dispatch_again(self):
        responses = self.responses(self.run_mcp(delegation(1, brief=PROPOSED), delegation(2, brief=PROPOSED)))
        self.assert_tool(responses[1], "verified", error=False)
        self.assert_tool(responses[2], "already_claimed", error=True)
        replay = self.responses(self.run_mcp(delegation(1, brief=PROPOSED)))
        self.assert_tool(replay[1], "already_claimed", error=True)
        self.assertEqual([entry[0] for entry in self.calls_made()], ["opus", "fetch"])

    def test_incomplete_prior_dispatch_cannot_be_replayed(self):
        (self.evidence / "opus-dispatch.started").touch()
        response = self.responses(self.run_mcp(delegation(1, brief=PROPOSED)))
        self.assert_tool(response[1], "already_claimed", error=True)
        self.assertFalse(self.calls_made())

    def test_worker_failure_is_preserved_and_prevents_replay(self):
        responses = self.responses(self.run_mcp(delegation(1, brief=PROPOSED), mode="ssh_failure"))
        self.assert_tool(responses[1], "failed", error=True)
        self.assertEqual((self.evidence / "opus.exit").read_text(), "255\n")
        self.assertIn("fixture remote failure", (self.evidence / "opus.stderr").read_text())
        self.assertTrue((self.evidence / "opus-dispatch.started").exists())
        outcome = json.loads((self.evidence / "opus-dispatch.json").read_text())
        self.assertEqual(outcome["status"], "failed")
        self.assertIn("255", outcome["reason"])
        replay = self.responses(self.run_mcp(delegation(1, brief=PROPOSED)))
        self.assert_tool(replay[1], "already_claimed", error=True)
        self.assertEqual([entry[0] for entry in self.calls_made()], ["opus"])

    def test_unverified_worker_receipt_cannot_expose_report(self):
        responses = self.responses(self.run_mcp(delegation(1, brief=PROPOSED), mode="bad_receipt"))
        result = self.assert_tool(responses[1], "failed", error=True)
        self.assertNotIn("untrusted_worker_report", result)
        self.assertEqual([entry[0] for entry in self.calls_made()], ["opus"])
        self.assertTrue((self.evidence / "opus.stdout").is_file())

    def test_uninitialized_and_untracked_requests_cannot_dispatch(self):
        response = self.responses(self.run_mcp(delegation(1, brief=PROPOSED), initialize=False))
        self.assertEqual(response[1]["error"]["code"], -32000)
        notification = delegation(1, brief=PROPOSED)
        del notification["id"]
        response = self.responses(self.run_mcp(notification))
        self.assertEqual(set(response), {0})
        self.assertFalse(self.calls_made())

    def test_rejects_public_scope_directory(self):
        self.evidence.chmod(0o755)
        process = self.run_mcp(delegation(1, brief=PROPOSED))
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("private evidence directory", process.stderr)
        self.assertFalse(self.calls_made())

    def test_rejects_invalid_scope_manifest(self):
        self.configuration["run_dir"] = CHECKOUT + "/logs"
        self.config_path.write_text(json.dumps(self.configuration), encoding="utf-8")
        process = self.run_mcp(delegation(1, brief=PROPOSED))
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("outside the worker checkout", process.stderr)
        self.assertFalse(self.calls_made())


if __name__ == "__main__":
    unittest.main()
