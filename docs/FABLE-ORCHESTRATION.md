# Let Fable lead a limited Opus assignment

When the user explicitly asks Fable to orchestrate an assignment, Codex can give Fable 5.2 a bounded task and one prepared Opus 5.5 worker. Fable decides whether the task is ready, writes the Opus brief, and reviews the worker's reported result. Codex sets the scope and worker permissions up front and verifies the actual changes before integration.

Use the [read-only advisor](ADVISOR.md) for a plan critique or diagnosis. Use this workflow when the user asks Fable to lead a specific implementation task.

## Set up the launchers

1. Install and authenticate the [Fable advisor client](ADVISOR.md#reference-setup) on the Codex orchestrator. The default orchestration path uses its local Fable transport with a dedicated role and an empty tool set. The direct path runs Fable with one private delegation tool.
2. Set up an [Opus worker](CLAUDE-WORKER.md) with the native Claude Code account and the worker runner. Verify its SSH alias and the account that owns its checkout.
3. Use [orchestrate-fable](../examples/fable-orchestrator/orchestrate-fable) from the CodexTandem checkout. When installing it elsewhere, keep [orchestrator-role.md](../examples/fable-orchestrator/orchestrator-role.md) and [opus-dispatch-mcp.py](../examples/fable-orchestrator/opus-dispatch-mcp.py) alongside the launcher.

Run `python3 examples/fable-orchestrator/smoke-test.py -v` for the launcher tests and `python3 examples/fable-orchestrator/direct-smoke-test.py -v` for the direct bridge tests.

## Run one authorized task

Codex writes an approved task contract using the [worker brief](WORKFLOW.md#2-write-the-fresh-worker-brief), including the exact files the worker owns, test commands, and acceptance criteria. Prepare one clean remote checkout at the named base. Use fresh private run and evidence directories outside the checkouts under existing parent directories. The approved contract and Opus's final report go to Fable, so keep credentials and unrelated private data out of both.

```sh
examples/fable-orchestrator/orchestrate-fable \
  --worker worker-one \
  --checkout /Users/worker/projects/task \
  --base FULL_COMMIT_SHA \
  --run-dir /Users/worker/task-logs/task-01 \
  --evidence-dir "$HOME/.local/state/codextandem/task-evidence-01" \
  --desktop-session \
  --allow-command "/usr/bin/python3 -m unittest -v" \
  < authorized-task.md
```

Use `--desktop-session` for a macOS worker whose Claude login is available in its signed-in desktop session. Both models run at extra-high effort (`xhigh`) by default. Change Fable's effort with `--fable-effort` or Opus's with `--effort` when requested. In the default path, `--fable-timeout` applies to each of the two Fable stages. The `--timeout` option applies to the single Opus assignment in either path.

The default path verifies Fable's planning response before dispatching. A stop decision returns the reason. A dispatch decision adds Fable's brief to the original authorized task. The host, checkout, base, allowed commands, and logs all come from the caller.

### Direct delegation on request

When the user explicitly asks Fable to delegate directly, add `--direct` to the same command. Codex prepares the assignment and starts the Fable session. Fable then controls the dispatch by calling `delegate_opus(brief)` and receives the worker's report in that same session.

The launcher supplies this tool over a private stdio MCP connection for the session. The tool can launch the assignment once over the configured SSH connection. Fable supplies the brief. The bridge combines it with the original task contract and uses the caller's fixed host, checkout, base commit, approved commands, model effort, and time limit. Credentials stay with the configured launcher and worker accounts.

The direct path uses one Fable session. Its total limit combines the Fable allowance from `--fable-timeout`, the Opus limit from `--timeout`, and time for transport. The bridge records the dispatch attempt before contacting the worker. If dispatch status is uncertain, check the original run before requesting a fresh one.

## Review the outcome

The local evidence directory contains the authorized task, Fable's planning or dispatch records, the submitted worker brief, the original SSH receipt, the worker's final report, and Fable's review when those stages complete. The Opus receipt must match the brief digest, base, model, effort, exits, and process closure before its report goes to Fable. Fable assesses the report as a set of worker claims.

In direct mode, `opus-dispatch.started` records that the single dispatch was attempted, `opus-dispatch.json` records its outcome, and `fable-direct.stdout` contains the original Fable session stream. Read `review.md` when the review completes.

Codex reviews the actual diff and original test output against the approved contract, checks file ownership, and decides what to accept. When a stage fails or connectivity drops, preserve the original run and resolve its status before assigning follow-up work. Each invocation has at most one worker dispatch.
