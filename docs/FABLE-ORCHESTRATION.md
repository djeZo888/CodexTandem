# Let Fable lead a limited Opus assignment

When the user explicitly asks Fable to orchestrate an assignment, Codex can give Fable 5.2 a bounded task and one prepared Opus 5.5 worker. Fable decides whether the task is ready, writes the Opus brief, and reviews the worker's reported result. Codex sets the scope and worker permissions, owns the SSH dispatch, and verifies the actual changes before integration.

Use the [read-only advisor](ADVISOR.md) for a plan critique or diagnosis. Use this workflow when the user asks Fable to lead a specific implementation task.

## Set up the launchers

1. Install and authenticate the [Fable advisor client](ADVISOR.md#reference-setup) on the Codex orchestrator. The orchestration launcher uses its local Fable transport with a dedicated role and an empty tool set.
2. Set up an [Opus worker](CLAUDE-WORKER.md) with the native Claude Code account and the worker runner. Verify its SSH alias and the account that owns its checkout.
3. Use [orchestrate-fable](../examples/fable-orchestrator/orchestrate-fable) from the CodexTandem checkout, or install it alongside [orchestrator-role.md](../examples/fable-orchestrator/orchestrator-role.md). Run `python3 examples/fable-orchestrator/smoke-test.py -v` for offline verification.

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

Use `--desktop-session` for a macOS worker whose Claude login is available in its signed-in desktop session. Both models run at extra-high effort (`xhigh`) by default. Change Fable's effort with `--fable-effort` or Opus's with `--effort` when requested. `--fable-timeout` applies to each of the two Fable stages, and `--timeout` applies to the single Opus assignment.

The launcher verifies the Fable planning response before dispatching. A stop decision returns the reason. A dispatch decision adds Fable's brief to the original authorized task. The host, checkout, base, allowed commands, and logs all come from the caller.

## Review the outcome

The local evidence directory contains the authorized task, Fable's decision, the submitted worker brief, the original SSH receipt, the worker's final report, and Fable's review when those stages complete. The Opus receipt must match the brief digest, base, model, effort, exits, and process closure before its report goes to Fable. Fable assesses the report as a set of worker claims.

Codex reviews the actual diff and original test output against the approved contract, checks file ownership, and decides what to accept. When a stage fails or connectivity drops, preserve the original run and resolve its status before assigning follow-up work. Each invocation has at most one worker dispatch.
