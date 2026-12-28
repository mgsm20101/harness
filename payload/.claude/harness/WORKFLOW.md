# Standalone workflow

All procedures are bundled as `harness-*` skills in `.claude/skills/` (Claude Code, Cline) or `.agents/skills/` (other agents; see AGENTS-COMPAT.md). No Spec Kit, Superpowers, plugin discovery, upstream commands or external workflow service is required. SOURCES.md records inspiration only. Your agent executes the instructions; Python 3.10+ supports optional installer/document validation. Application builds/tests still need that application's own toolchain.

| Stage | Bundled procedure | Exit condition |
|---|---|---|
| Understand | harness-understand | PROJECT-MAP.md current for the affected area, unknowns listed |
| Sync | harness-sync | registry matches the files: moves relinked, new documents registered, stale features reported |
| Start | harness-start | observed baseline, scope and canonical paths |
| Grill | harness-grill (main session only) | user confirmed the shared understanding; every branch resolved, assumed or deferred with an owner |
| Define/plan/tasks | harness-plan + harness-feature | measurable requirements, one consistent plan, traceable tasks |
| Refine | harness-refine | SWOT loop converged (no critical/high issue open) or stopped at the round limit, and the user decided on every remaining weakness (accepted, extra rounds or out of scope) |
| Learn | harness-learn | lesson L-NNN in LESSONS.md with a concrete rule and scope; promoted to a check or policy rule only after approval |
| Report bug | harness-bug | complete report, duplicates checked, BUG-NNN registered with severity; fix now, later, won't fix or duplicate decided |
| Diagnose/fix | harness-implement | reproduced defect and supported root cause before fix |
| Implement/test | harness-implement | scoped changes, meaningful test evidence and visible failures |
| Review | harness-review | findings and dispositions; unresolved blockers explicit |
| Verify | harness-evidence | fresh actual checks at final revision; limitations recorded |
| Close | harness-close | requirement coverage, review disposition and supported acceptance |
| Handover | harness-handover | durable state and next exact action |
| Release | harness-release | version bumped by change class, CHANGELOG written, release verified; tag only on user approval |

For planning or inspection only, including resumed work, keep every proposed change in chat. All file and registry steps below require permission to save. Design acceptance, permission to persist, execution and release are distinct scopes. Respect explicit stop conditions even when a hook suggests a retry.

Feature: start → classify → grill → plan ⇄ SWOT refine → implement/test → review → verify → close → release → handover.

Bug: report (harness-bug) → start → diagnose → fix plan ⇄ SWOT refine → failing regression → minimal fix → review → verify → close → release (PATCH, with the next release) → handover, then learn (harness-learn).

## Risk workflow

Record change_kind (documentation, behavior or maintenance), risk_factors and workflow on each new feature, bug and task. Use data-loss, authorization, public-contract, or difficult-rollback for the corresponding risks. High and critical bugs also require Strict. Pick the highest route required across the parent change and tasks. Escalation is allowed. Keep class for release and compatibility decisions.

| Workflow | Minimum | Verification and review |
| --- | --- | --- |
| Fast | Clear documentation-only change without listed risk | Brief plan, appropriate structural or manual verification, review the diff. Skip optional interviewing and SWOT |
| Standard | Ordinary behavior change or maintenance | Acceptance and verification per task, one focused critique, task review, integrated evidence and full diff review |
| Strict | Any listed risk or high/critical bug | Impact, alternatives, failure cases and rollback. Independent or human review plus integrated evidence. An unavailable reviewer blocks closure unless approval for an exception is recorded |

These fields are additive. Existing records without them follow their historical closure contract. When a current change uses the workflow fields, linked tasks must also declare their workflow. For each task, link requirements both ways and record acceptance (list of observable criteria) and verification (command argv).

For a behavior task, link red and green evidence both ways. Both share test_id and verification argv. Red has test_phase=red, failure_kind=expected-behavior, observed_failure, a nonzero exit_code and its own sha256 snapshot. Green has test_phase=green, result=pass and the final revision. If red-first proof is unavailable, record tdd_exception with reason and approved_by. Never infer an observed failure from a later mutation or an environment error.

On the feature closure, or on a closed bug, store a review object. Include mode (self, independent or human), reviewer, task_ids (all reviewed tasks), findings and, for Standard/Strict, integration_evidence (ID of linked passing integration or acceptance evidence at the final revision). When approved, record a Strict independence_exception with reason and approved_by. Each finding has id, severity and status. A disputed or verified finding links passing evidence and gives a reason. An accepted-risk finding needs reason and approved_by. Critical risks cannot be accepted through that status. Open or fix-pending findings block closure when high, critical or explicitly marked blocking. Review every task before reviewing the combined diff.

## Change class: size decides depth and version
Classify every request at start, confirm it during grill, and record `class` in the run record and the feature narrative. Each class sets how much process runs and which version part is bumped (Semantic Versioning: MAJOR.MINOR.PATCH).

| Class | What it is | Grill | Refine rounds | ADR | Review | Version bump |
|---|---|---|---|---|---|---|
| `major` | breaking change: removed or renamed public API, command, config key, data format or behaviour users rely on; a required migration | full | up to 5 including critic B after convergence | required | full two-pass, plus one second-critic (B) pass | MAJOR (x.0.0) |
| `feature` | new capability, backward compatible | full | up to 5 | when a costly decision is made | full two-pass | MINOR (x.y.0) |
| `small` | bug fix, small function, internal refactor, performance or text fix with no new capability | focused | 1 | no | focused on the diff | PATCH (x.y.z) |
| `chore` | docs, tests, tooling or process only; nothing shipped changes | focused or skipped | 0 | no | light | none (rides with the next release) |

Rules:
- Before 1.0.0 a breaking change bumps MINOR, and a feature or fix bumps PATCH.
- When in doubt between two classes, take the larger one. Downgrading needs the user's agreement.
- Re-check the class against the real diff before release. A change classified `small` that turns out to break compatibility is escalated to the user and reclassified; it is never shipped as a patch silently.
- One release takes the largest class among the closed features it contains.
- Second critic (`major` only): after critic A converges, a separate critic B reviews once if budget remains. At the cap report confirmation pending and ask before extending. B's critical or high issues re-enter the loop with the prefix `B-` and share the same 5-round limit. The `major` review stage uses the same pattern.
- Stall detection applies to every class: a round whose issues have the same locations and types as the previous round (IDs are ignored) stops the loop, and the remaining weaknesses go to the user.

Limits: the same failure gets at most 3 fix attempts, and the same review finding at most 3 rounds. Then the task is `blocked` and the user decides. Every task starts by reading the matching rules in LESSONS.md. `.claude/harness/tools/check.py` runs the project checks listed in `checks.json`; in Claude Code and Antigravity a Stop hook can run it before every finish. There, `.claude/harness/tools/hooks.py` also gates the first edit of each code file set until the facts are stated, blocks git hook bypasses, and injects session memory at start; suggest `/compact` after plan approval and before review.

## Orchestrator and subagents
The main session running harness-workflow is the orchestrator. Subagents cannot start subagents, so coordination never moves into one. Stages are delegated to the subagents in `.claude/agents/` (Antigravity: `.agents/agents/`): `harness-explorer`, `harness-planner`, `harness-critic`, `harness-implementer` and `harness-reviewer`. Draft-only briefs pass each input by ID and content, and return full content without a result file. In authorized file mode each writes `docs/.records/runs/<RUN-ID>/<stage>-<round>.md` and ends its reply with a `HARNESS-RESULT` block. The orchestrator reads the block, falls back to the result file, and marks the stage blocked if both are missing; it never assumes a silent subagent succeeded. Without subagent support the orchestrator runs the same procedure inline and labels it. Amend existing spec/tasks only as needed; do not force a new feature specification for a small regression.
Resume: read the workflow record and working tree, invalidate stale evidence, then continue the first incomplete stage. A changed requirement invalidates dependent planning and coverage; changed code requires fresh verification. Governance-only requests do not authorize code implementation.

## Testing and completion
Use red/green/refactor for behavior changes, actual observed outputs, and meaningful integration/acceptance checks where appropriate. Record justified exceptions; never fabricate red-first history. Capture command, cwd, timestamp, revision, result/exit code, relevant test counts and limitations. A zero exit code with no relevant tests is insufficient. Failed and unrun checks remain visible. Python registry validation is document validation, not application acceptance.

## Persistence
Use templates/workflow-run.md for a run record in the project's canonical location, default `docs/.records/runs/<RUN-ID>/run.md` next to the per-stage result files. Register kind=document and link the feature. Record pending/running/passed/blocked/skipped in its stage table, with a reason for skips; these are narrative stage states, not registry states. The validator does not verify narrative stage history. Retain actual input/output paths, revision and evidence IDs. Do not duplicate existing specs/plans/tasks or restart accepted stages without cause.

## Editing and limitations
Authorized targeted repairs to current files are normal work. Read first, preserve unrelated content, and record why an edit was needed. Keep accepted ADR reasoning and evidence history through superseding/correcting records. Installation never replaces existing files. No automatic deletion, physical archival, commits or deployment. Missing application tools or unavailable execution block dependent verification; document what remains rather than claiming success. Existing optional domain skills may complement the harness but are never required for its workflow.
