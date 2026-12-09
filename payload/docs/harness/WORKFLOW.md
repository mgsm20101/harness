# Standalone workflow

All procedures are bundled under `.claude/skills/harness-*`. No Spec Kit, Superpowers, plugin discovery, upstream commands or external workflow service is required. SOURCES.md records inspiration only. Claude Code executes the instructions; Python 3.10+ supports optional installer/document validation. Application builds/tests still need that application's own toolchain.

| Stage | Bundled procedure | Exit condition |
|---|---|---|
| Understand | harness-understand | PROJECT-MAP.md current for the affected area, unknowns listed |
| Sync | harness-sync | registry matches the files: moves relinked, new documents registered, stale features reported |
| Start | harness-start | observed baseline, scope and canonical paths |
| Define/plan/tasks | harness-plan + harness-feature | measurable requirements, one consistent plan, traceable tasks |
| Refine | harness-refine | SWOT loop converged (no critical/high issue open), round limit reported, or risk accepted by the user |
| Diagnose/fix | harness-implement | reproduced defect and supported root cause before fix |
| Implement/test | harness-implement | scoped changes, meaningful test evidence and visible failures |
| Review | harness-review | findings and dispositions; unresolved blockers explicit |
| Verify | harness-evidence | fresh actual checks at final revision; limitations recorded |
| Close | harness-close | requirement coverage, review disposition and supported acceptance |
| Handover | harness-handover | durable state and next exact action |

Feature: start → plan ⇄ SWOT refine → implement/test → review → verify → close → handover.
Bug: start → diagnose → fix plan ⇄ SWOT refine → failing regression → minimal fix → review → verify → close.

## Orchestrator and subagents
The main Claude Code session running harness-workflow is the orchestrator. Subagents cannot start subagents, so coordination never moves into one. Stages are delegated to `.claude/agents/harness-explorer`, `harness-planner`, `harness-critic`, `harness-implementer` and `harness-reviewer`. Each writes `docs/harness/runs/<RUN-ID>/<stage>-<round>.md` and ends its reply with a `HARNESS-RESULT` block. The orchestrator reads the block, falls back to the result file, and marks the stage blocked if both are missing; it never assumes a silent subagent succeeded. Without subagent support the orchestrator runs the same procedure inline and labels it. Amend existing spec/tasks only as needed; do not force a new feature specification for a small regression.
Resume: read the workflow record and working tree, invalidate stale evidence, then continue the first incomplete stage. A changed requirement invalidates dependent planning and coverage; changed code requires fresh verification. Governance-only requests do not authorize code implementation.

## Testing and completion
Use red/green/refactor for behavior changes, actual observed outputs, and meaningful integration/acceptance checks where appropriate. Record justified exceptions; never fabricate red-first history. Capture command, cwd, timestamp, revision, result/exit code, relevant test counts and limitations. A zero exit code with no relevant tests is insufficient. Failed and unrun checks remain visible. Python registry validation is document validation, not application acceptance.

## Persistence
Use templates/workflow-run.md for a run record in the project's canonical location, default `docs/harness/runs/<RUN-ID>/run.md` next to the per-stage result files. Register kind=document and link the feature. Record pending/running/passed/blocked/skipped in its stage table, with a reason for skips; these are narrative stage states, not registry states. The validator does not verify narrative stage history. Retain actual input/output paths, revision and evidence IDs. Do not duplicate existing specs/plans/tasks or restart accepted stages without cause.

## Editing and limitations
Authorized targeted repairs to current files are normal work. Read first, preserve unrelated content, and record why an edit was needed. Keep accepted ADR reasoning and evidence history through superseding/correcting records. Installation never replaces existing files. No automatic deletion, physical archival, commits or deployment. Missing application tools or unavailable execution block dependent verification; document what remains rather than claiming success. Existing optional domain skills may complement the harness but are never required for its workflow.
