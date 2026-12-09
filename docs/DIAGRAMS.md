# Diagrams

The SVGs are readable previews for Markdown and sharing. The matching Mermaid files are editable source. Amber boxes and dashed arrows show the optional Fable roles. Blue tracks Codex planning and dispatch. Green shows the coding workers.

## Host topology

![Codex sets scope and reviews results. Fable can advise or launch one scoped Opus assignment directly through a private task bridge.](diagrams/topology.svg)

[Editable Mermaid source](diagrams/topology.mmd)

The orchestrator has direct SSH access to each ordinary worker account. Each worker runs independent CLI sessions in isolated checkouts. A Mac worker can run [Codex and Claude Code](CLAUDE-WORKER.md) under the same account. GitHub stores reviewed project history. The macOS desktop, VMs, GPUs, services, and devices are shared resources with an explicit owner for each task.

An optional highly capable advisor, such as Fable 5.2, connects only to the orchestrator. It receives a focused brief and evidence and returns a critique or diagnosis. It does not own files, dispatch workers, integrate changes, or publish. Workers report blockers to the orchestrator, never directly to the advisor.

For [limited Fable orchestration](FABLE-ORCHESTRATION.md), the user explicitly asks Fable to lead one Opus assignment. Fable authors the brief and reviews the worker's outcome. Codex normally dispatches the assignment. If the user explicitly asks for direct delegation, Fable calls a private task bridge that dispatches the approved worker over SSH. Codex supplies the scope and verifies the result before integration in either path.

## Task lifecycle

![Default delivery workflow with optional user-requested plan review or escalation when both worker and orchestrator cannot solve a problem](diagrams/workflow.svg)

[Editable Mermaid source](diagrams/workflow.mmd)

The important gate is between a returned result and integration: inspect the original exits and logs, verify the diff or bundle, and prove the exact task process group is closed. Long waits use ordinary tooling; another useful worker session begins with a fresh brief.

The optional advisor has two main entry points:

1. The user explicitly asks for a plan review by the advisor.
2. An assigned worker and the orchestrator both cannot resolve the issue or find a workable approach after examining the evidence.

The orchestrator verifies the advice, records its disposition, and sends any implementation work back to a capable worker with a fresh bounded brief. If the advisor is unavailable, including `LIMIT_REACHED`, the orchestrator reports the actual reason and lets the user choose whether to continue without the requested review or resolve access or credits and retry. A missing answer never silently passes a requested review gate.

## Ownership and shared resources

![Disjoint worker ownership converges on orchestrator review and serial integration; the optional advisor owns no files or resources](diagrams/ownership.svg)

[Editable Mermaid source](diagrams/ownership.mmd)

Different workers can implement independently against one agreed contract. Shared integration state and runtime resources remain serialized. Physical hosts, concurrent sessions, and shared resource slots are different planning dimensions. The optional advisor adds a second opinion without changing any ownership boundary.

Use lower-cost capable models for ordinary implementation where they meet the task requirements, while preserving exact user model selections. Selective premium reasoning can reduce repeated failed attempts on hard problems; it is not a measured savings guarantee and does not replace acceptance tests. See [Optional advisor](ADVISOR.md) for setup and use.

## Editing

Edit `.mmd` for Mermaid renderers, or edit the SVG directly with a vector editor or text editor. Keep labels consistent with [Workflow](WORKFLOW.md) and [Optional advisor](ADVISOR.md). The SVG files use native vector shapes and text, have no script or external asset dependencies, and can be opened directly in a browser.
