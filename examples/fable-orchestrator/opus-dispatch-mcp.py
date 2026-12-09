#!/usr/bin/env python3
"""Expose one Codex-approved Opus assignment over a private MCP stdio connection."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path, PurePosixPath
import re
import runpy
import sys
from types import SimpleNamespace


WORKFLOW = runpy.run_path(str(Path(__file__).resolve().with_name("orchestrate-fable")))
WorkflowError = WORKFLOW["WorkflowError"]
PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
BRIEF_LIMIT = 12_000
REPORT_LIMIT = 12_000
MESSAGE_LIMIT = 256 * 1024
TOOL = {
    "name": "delegate_opus",
    "description": "Dispatch the single Codex-approved assignment to Opus. Supply a brief within its approved scope.",
    "inputSchema": {
        "type": "object",
        "properties": {"brief": {"type": "string", "minLength": 1, "maxLength": BRIEF_LIMIT}},
        "required": ["brief"],
        "additionalProperties": False,
    },
}


def load_dispatch(evidence):
    stat = evidence.stat()
    if not evidence.is_dir() or stat.st_uid != os.getuid() or stat.st_mode & 0o077:
        raise WorkflowError("use a private evidence directory owned by the current account")
    config = json.loads((evidence / "dispatch-config.json").read_text(encoding="utf-8"))
    fields = {"worker", "checkout", "run_dir", "base", "effort", "timeout", "desktop_session", "allow_command"}
    if not isinstance(config, dict) or set(config) != fields:
        raise WorkflowError("invalid dispatch configuration fields")
    if not isinstance(config["worker"], str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", config["worker"]):
        raise WorkflowError("invalid dispatch worker alias")
    if not isinstance(config["base"], str) or not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", config["base"]):
        raise WorkflowError("invalid dispatch base commit")
    for key in ("checkout", "run_dir"):
        value = config[key]
        if not isinstance(value, str) or any(ord(char) < 32 for char in value):
            raise WorkflowError(f"invalid dispatch {key}")
        path = PurePosixPath(value)
        if not path.is_absolute() or value.startswith("//") or str(path) != value or ".." in path.parts:
            raise WorkflowError(f"invalid dispatch {key}")
    checkout, run_dir = map(PurePosixPath, (config["checkout"], config["run_dir"]))
    if checkout == run_dir or checkout in run_dir.parents:
        raise WorkflowError("dispatch run directory must be outside the worker checkout")
    if config["effort"] not in WORKFLOW["EFFORT_LEVELS"]:
        raise WorkflowError("invalid dispatch effort")
    if type(config["timeout"]) is not int or config["timeout"] < 1:
        raise WorkflowError("invalid dispatch timeout")
    if type(config["desktop_session"]) is not bool:
        raise WorkflowError("invalid dispatch desktop session setting")
    if not isinstance(config["allow_command"], list) or not all(
        isinstance(command, str) and command.strip() for command in config["allow_command"]
    ):
        raise WorkflowError("invalid dispatch command list")
    contract = (evidence / "authorized-task.md").read_text(encoding="utf-8")
    if not contract.strip():
        raise WorkflowError("the approved task is empty")
    return SimpleNamespace(evidence_dir=evidence, **config), contract


def save_outcome(evidence, outcome):
    temporary = evidence / "opus-dispatch.json.tmp"
    temporary.write_text(json.dumps(outcome, indent=2) + "\n", encoding="utf-8")
    temporary.replace(evidence / "opus-dispatch.json")


def tool_result(status, *, error=False, **fields):
    return {
        "content": [{"type": "text", "text": json.dumps({"status": status, **fields})}],
        "isError": error,
    }


def delegate(args, contract, parameters):
    values = parameters.get("arguments")
    if parameters.get("name") != TOOL["name"] or not isinstance(values, dict) or set(values) != {"brief"}:
        return tool_result("rejected", error=True, reason="Provide only the brief to delegate_opus.")
    proposed = values["brief"]
    if not isinstance(proposed, str) or not proposed.strip() or len(proposed) > BRIEF_LIMIT:
        return tool_result("rejected", error=True, reason=f"Use a nonempty brief of at most {BRIEF_LIMIT} characters.")
    evidence = args.evidence_dir
    try:
        with (evidence / "opus-dispatch.started").open("x", encoding="utf-8") as marker:
            marker.write(datetime.now(timezone.utc).isoformat() + "\n")
    except FileExistsError:
        return tool_result("already_claimed", error=True, reason="This job has one dispatch. Inspect the existing evidence.")
    try:
        brief = WORKFLOW["worker_brief"](contract, proposed)
        (evidence / "opus-brief.md").write_text(brief, encoding="utf-8")
        verified = WORKFLOW["invoke_worker"](args, brief)
        report = WORKFLOW["fetch_worker_report"](args)
    except (WorkflowError, OSError, UnicodeError) as error:
        save_outcome(evidence, {"status": "failed", "reason": str(error)})
        return tool_result("failed", error=True, reason="Inspect the original worker evidence before any follow-up.")

    outcome = {"status": "verified", "verified_execution": verified}
    save_outcome(evidence, outcome)
    return tool_result("verified", verified_execution=verified, untrusted_worker_report=report[:REPORT_LIMIT],
                       report_truncated=len(report) > REPORT_LIMIT)


def respond(request_id, **body):
    print(json.dumps({"jsonrpc": "2.0", "id": request_id, **body}), flush=True)


def serve(args, contract):
    initialized = False
    ready = False
    while raw := sys.stdin.buffer.readline(MESSAGE_LIMIT + 1):
        if len(raw) > MESSAGE_LIMIT:
            respond(None, error={"code": -32600, "message": "Message too large"})
            return
        try:
            request = json.loads(raw)
        except (json.JSONDecodeError, UnicodeError):
            respond(None, error={"code": -32700, "message": "Parse error"})
            continue
        if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
            respond(None, error={"code": -32600, "message": "Invalid request"})
            continue
        method = request.get("method")
        if "id" not in request:
            if initialized and method == "notifications/initialized":
                ready = True
            continue
        request_id = request["id"]
        if type(request_id) not in (int, str) or not isinstance(method, str):
            respond(None, error={"code": -32600, "message": "Invalid request"})
            continue
        params = request.get("params", {})
        if not isinstance(params, dict):
            respond(request_id, error={"code": -32602, "message": "Invalid parameters"})
            continue
        if method == "initialize":
            requested = params.get("protocolVersion")
            initialized = True
            respond(request_id, result={
                "protocolVersion": requested if requested in PROTOCOLS else PROTOCOLS[0],
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "CodexTandem Opus dispatch", "version": "1.0.0"},
            })
        elif method == "ping":
            respond(request_id, result={})
        elif not ready:
            respond(request_id, error={"code": -32000, "message": "MCP initialization required"})
        elif method == "tools/list":
            respond(request_id, result={"tools": [TOOL]})
        elif method == "tools/call":
            respond(request_id, result=delegate(args, contract, params))
        else:
            respond(request_id, error={"code": -32601, "message": "Method not found"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        dispatch, contract = load_dispatch(args.evidence_dir.resolve(strict=True))
        serve(dispatch, contract)
        return 0
    except (WorkflowError, OSError, UnicodeError, json.JSONDecodeError) as error:
        print(f"Opus MCP: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
