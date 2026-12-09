# Optional Claude Opus 5.5 worker

The Codex orchestrator can assign a bounded implementation task to Claude Code over the same verified SSH connection it uses for Codex workers. Claude Code runs on the worker and calls Anthropic for model inference. It can edit its task checkout and run local tools you authorize. Keep Codex and Claude in separate checkouts even when they share one Mac.

## Set up the worker

1. Establish [ordinary-account SSH access](SETUP.md#2-establish-dedicated-ssh-access). Install Git, Python 3, the project tools, and [Anthropic's native Claude Code](https://code.claude.com/docs/en/setup) for the worker account. Check the installed version against the [model support table](https://code.claude.com/docs/en/model-config). The runner's file boundaries require Claude Code 2.1.314 or later.
2. The account owner runs `~/.local/bin/claude auth login --claudeai` in the worker's own Terminal and completes the browser flow. Verify `claude auth status` in that Terminal. Claude Code saves its own login, separate from a Claude browser or desktop app session. [Claude Code authentication](https://code.claude.com/docs/en/authentication)
3. Review and copy [run-claude-worker](../examples/claude-worker/run-claude-worker) to the worker's `~/.local/bin/` with mode 755. Check `~/.local/bin/run-claude-worker --help` over SSH. Run `python3 examples/claude-worker/smoke-test.py -v` from the CodexTandem checkout to verify the wrapper offline.

## Dispatch an SSH coding task

Prepare a clean, dedicated clone or worktree at the agreed full commit ID. Write a fresh [worker brief](WORKFLOW.md#2-write-the-fresh-worker-brief), including the exact files and resources it owns and the checks you accept. Create a private parent directory for run logs outside the checkout.

```sh
# Replace the checkout, full SHA and run directory with the actual task values.
ssh -T -o BatchMode=yes worker-one '
  "$HOME/.local/bin/run-claude-worker" \
    --checkout "$HOME/projects/feature-task" \
    --base FULL_COMMIT_SHA \
    --run-dir "$HOME/task-logs/feature-task-01" \
    --timeout 1800 \
    --allow-command "python3 -m unittest"
' < brief.md > worker-receipt.json
ssh_exit=$?
```

If Claude Code is signed in on the macOS desktop and an SSH shell reports it signed out, add `--desktop-session` to the runner invocation. The runner uses a temporary user LaunchAgent to execute in the worker account's signed-in macOS desktop session, where the normal Claude CLI can use its existing login. The desktop user must be the same ordinary account as the SSH user. This path supports unattended terminal coding and returns the same receipt and exit status over SSH.

The runner pins `claude-opus-5-5` and defaults to extra-high effort (`xhigh`) and 1,800 seconds. Pass `--effort` when the user explicitly requests a different level. The runner starts with file tools and optional sandboxed Bash. Each repeatable `--allow-command` grants a specific shell command such as the approved local test. Omit the option for a file-only job. Some read-only shell operations are automatically available once Bash is enabled. Project and user customizations are suppressed for this run, managed Claude policy still applies, and the brief must include the project instructions required for the task.

The new run directory holds the original brief, `events.jsonl`, `stderr.log`, the result and final message when available, and `receipt.json`. The receipt includes model usage, native CLI status, wrapper status, and a process group closure observation. Record the SSH status independently. Exit 4 asks for sign-in, exit 7 flags unresolved model identity, and exit 124 reports a timeout. After an interrupted SSH connection, check the original host and run directory before retrying.

Review the actual diff and test evidence on the worker before integrating. The runner leaves edits in the task checkout. Use the existing [review and integration workflow](WORKFLOW.md#6-review-before-integration) and verify closure before reassigning the checkout. The first live acceptance should use a disposable repository and ask Opus to read a fixture, make a reversible edit, and run one approved local check. Examine the actual edit, original tool events, reported model, and the final statuses.

## Delegate a native macOS app check

Use an interactive Claude Code session on the worker's signed-in macOS desktop when the task needs mouse, keyboard, or screen access. Give the session exclusive ownership of the worker desktop. Anthropic requires macOS 14 or later and an eligible Claude plan for computer use. [Claude Code computer use](https://code.claude.com/docs/en/computer-use)

For SSH access to the interactive session, first install tmux on the worker. From the worker's **local desktop Terminal**, start a dedicated tmux server and leave its control window open. The dedicated socket keeps this server separate from ones started over SSH.

```sh
# On the macOS worker's desktop Terminal.
tmux -L codextandem-gui new-session -s tandem-gui
```

The orchestrator can attach through the worker's existing SSH connection, create a task window in that server, and launch interactive Claude from an isolated checkout. The initial approval steps can be completed in the worker's local Terminal.

```sh
# On the orchestrator. Use the installed tmux path on the worker.
ssh -t worker-one '/opt/homebrew/bin/tmux -L codextandem-gui attach-session -t =tandem-gui'

# In a task window of the attached session.
cd /path/to/isolated-checkout
"$HOME/.local/bin/claude" --model claude-opus-5-5 --effort xhigh
```

Inside Claude, run `/mcp`, enable the built-in `computer-use` server, and request a harmless app check. The desktop user grants Accessibility and Screen Recording when prompted. On first use of an app in each session, approve the named app in the interactive terminal. Attach to the same session over SSH to provide the brief and inspect progress. The desktop may need to stay unlocked during the test.

Verify the actual app action and capture the outcome in the task receipt. Close Claude when finished so it releases the computer-use lock, then detach from tmux if the control session is still needed. If the desktop-started tmux route fails on that Mac, run the session directly in its local Terminal and retain the same task and evidence boundaries.
