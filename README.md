# CodexTandem

A practical guide to coordinating coding agents across your own computers.

One Codex orchestrator owns the plan, interfaces, review, integration, and publication. Workers run independent Codex or optional Claude Code sessions over SSH, implement bounded tasks in isolated checkouts, and return changes with the original execution evidence.

**Claude Fable 5.2** can advise on a requested plan review or a blocker that both a worker and Codex cannot resolve. On explicit request, Fable can also lead one bounded **Claude Opus 5.5** assignment. Codex normally dispatches the worker from Fable's brief. When the user explicitly asks for direct delegation, Fable can start the assignment through a private, single-task tool. Codex fixes the scope up front and verifies the result before integration.

![Fable can advise Codex or lead one scoped Opus assignment. An explicit request enables direct dispatch through a private task bridge.](docs/diagrams/topology.svg)

## Start here

1. [Set up hosts, SSH, authentication, and isolated workspaces](docs/SETUP.md).
2. [Choose GitHub access and understand its limits](docs/ACCESS.md).
3. [Dispatch, close, review, and integrate a task](docs/WORKFLOW.md).
4. [View the diagrams and edit their Mermaid sources](docs/DIAGRAMS.md).
5. Optional: [add a premium advisor for plan review and hard blockers](docs/ADVISOR.md).
6. Optional: [add a Claude Opus 5.5 worker for coding and native macOS app checks](docs/CLAUDE-WORKER.md).
7. Optional: [let Fable lead a bounded Opus assignment](docs/FABLE-ORCHESTRATION.md).

## Optional advisor, selective spending

Use capable, lower-cost models for the work they can complete reliably. Reserve expensive reasoning for the difficult decisions and blockers where those models struggle, then return implementation to the workers. A focused premium consultation can reduce the overall cost of repeated failed attempts or rework; paying for the premium model on every routine task loses that advantage. Savings depend on the workload and have not been measured for this guide.

Consult the advisor in two cases:

- **Requested plan review:** the user explicitly asks the advisor to review a plan.
- **Unresolved problem:** a worker cannot solve the problem, and the orchestrator examines the evidence but also cannot resolve it or find a solution.

A worker reports its blocker to the orchestrator; it does not call the advisor directly. The advisor is optional, may still be unable to solve the problem, and does not replace tests or the orchestrator's judgment. When it is unavailable, report that fact and let the user choose whether to continue without the review or restore access or credits. See [Advisor setup and use](docs/ADVISOR.md) for the reference wrapper, limits, and examples.

The Fable advisor, Fable orchestration, and Opus worker launchers default to extra-high effort (`xhigh`). Use a different effort when the user explicitly requests it.

## The operating rules

- Give each task one owner, a named base commit, a file boundary, and a testable outcome.
- Parallelize independent work. Separate physical machines, concurrent sessions, and shared resource capacity when planning.
- Keep worker context small. A follow-up is a fresh brief with the relevant contract, work delta, and outcomes.
- Close paid worker sessions during long downloads, model loads, and dependency waits. Reopen a fresh session when useful work is ready.
- Inspect original logs and native, wrapper, and outer exit statuses. Verify the submitted diff or bundle and process closure before integration.
- Label missing evidence `UNKNOWN`, partial evidence `PARTIAL`, and checks that were not run `NOT_TESTED`.
- Reserve time for integrated testing and rehearsal. Cut optional features when the deadline is threatened.
- Let the user choose the timebox. Keep working in the active orchestrator chat until the task is complete or the user changes the scope; there is no automatic three-hour handoff.

## What you need

The orchestrator and workers need Git, SSH, the project toolchain, and the authenticated CLI for their assigned role. Use ordinary worker accounts and dedicated SSH keys. A shared GPU, macOS desktop, VM, service, or device is an explicitly assigned resource. The orchestrator assigns ownership for each use.

This repository contains documentation, diagrams, an [advisor wrapper](examples/advisor/), an [SSH worker runner](examples/claude-worker/), and a [limited orchestration launcher](examples/fable-orchestrator/). Adapt the examples to your environment and invoke them when assigning work. The core Codex workflow works with a Codex account alone. Start with one worker and a small real task, then add parallel sessions when their ownership and dependencies are clear.

The command examples follow [official OpenAI documentation for non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode) and local CLI help checked on 2026-10-02. Check your installed version and available model identifiers before dispatch.

## Example task split

| Owner | Work | Exclusive boundary | Shared dependency |
| --- | --- | --- | --- |
| Orchestrator | Interface contract, review, integration, release | Default branch and release decisions | Integration environment |
| Optional advisor | Requested plan critique or diagnosis after worker and orchestrator are stuck | No file ownership, dispatch, or integration | Evidence supplied by the orchestrator; separate model account |
| Optional Fable lead | Brief one approved Opus worker, start it directly when requested, and review its result | Codex fixes the task scope and worker and owns integration | Verified Fable and Opus sessions |
| Worker 1 | API implementation and unit tests | API module and its tests | Agreed interface contract |
| Worker 2 | UI implementation and component tests | UI module and its tests | Same contract; mock until API is ready |
| Worker 3 | Independent tool or adapter | Adapter module and its tests | Shared device access only through an assigned gate |

Multiple sessions on one physical worker can help when files and resources are disjoint. They still share that machine's CPU, memory, disk, and network. Adding hosts does not remove the serial integration and acceptance work.

## License

[MIT](LICENSE).
