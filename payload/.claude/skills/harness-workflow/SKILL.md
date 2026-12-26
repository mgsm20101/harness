---
name: harness-workflow
description: "Use when running or resuming a standalone feature or bug lifecycle from requirements through classification, planning, SWOT refinement, implementation, tests, review, closure and release."
---

# harness-workflow

Read `docs/harness/POLICY.md`, `docs/harness/WORKFLOW.md` and the relevant existing project instructions first. This harness is self-contained: do not discover, install or invoke Spec Kit or Superpowers.

## You are the orchestrator
The main session that runs this skill is the only orchestrator. Subagents cannot start other subagents, so never ask one to coordinate the workflow. You own the run record, the registry and every user-facing decision; subagents do one stage each and return.

Bundled subagents in `.claude/agents/` (Antigravity: `.agents/agents/`, started with `invoke_subagent`; Codex and other agents: none, run each stage inline and label it):

| Stage | Subagent | Writes |
|---|---|---|
| plan / revise | harness-planner | spec, plan, tasks |
| SWOT critique | harness-critic | result file only |
| implement | harness-implementer | code and tests in task scope |
| review | harness-reviewer | result file only |

If a subagent is not available in this session (not listed, or the Agent tool is missing), do that stage yourself by following the named SKILL.md, and record `mode: inline` for the stage. Do not stop the workflow for that reason. For any other tool a skill names that your agent does not have, use the equivalent in `docs/harness/AGENTS-COMPAT.md`.

## Run
1. Start: follow harness-start. Read the rows of `docs/harness/LESSONS.md` whose scope matches the request: each `rule` is a requirement, each `hint` is advice. Establish scope, current revision, working-tree state and the next incomplete stage. Create or reopen the run record from `docs/harness/templates/workflow-run.md` at `docs/harness/runs/<RUN-ID>/run.md` (RUN-ID = the DOC ID) and register it as a document.
2. Classify: decide the change class (`major`, `feature`, `small`, `chore`) from the request and the code it touches, using the table in WORKFLOW.md. Tell the user the class and its reason in one line. Record it in the run record. The class sets grill depth, refine rounds, review depth and the version bump.
3. Grill, plan and refine in plan mode (harness-plan → Plan mode). Show the final plan with the plan-review layout, and write nothing until the user approves. First interview the user with harness-grill (you, the main session, ask; subagents never do), then run the loop in `.claude/skills/harness-refine/SKILL.md` (plan → SWOT → revise) until it converges, reaches its round limit or the user accepts. For a bug, first make sure it is registered with harness-bug, then begin with the diagnosis procedure in harness-implement, then refine the fix plan the same way.
4. Implement: only when the user's request authorizes code changes. Delegate one task at a time to harness-implementer.
   - The same failure gets at most 3 fix attempts (harness-implement → "Three attempts, then stop"). Then mark the task `blocked`, report to the user, and suggest `/harness-learn`.
5. Review: delegate to harness-reviewer. On `changes-required`, send the findings back to harness-implementer, then review again. After at most 3 review rounds on the same finding, escalate to the user. For `major`, once the review is `ready`, run one confirmation review with a second, fresh harness-reviewer (reviewer B, findings prefixed `B-`); a critical or high B finding goes back to implementation.
6. Verify and close yourself with harness-evidence and harness-close.
7. Release: when the user wants to ship, or the project releases per feature, run harness-release. It bumps the version by class, writes the CHANGELOG and asks before any tag. Otherwise the closed feature waits for the next release.
8. Hand over with harness-handover. If a bug was fixed, a check failed three times, or review found a repeated mistake, suggest `/harness-learn`.

Context: at stage boundaries (after the plan is approved, and before review) suggest `/compact` to the user. With the hooks installed, the run and its next stage come back afterwards; without them, reread the run record. Code edits go through the fact gate (`tools/harness/hooks.py`): give the 4 facts it asks for, for the whole file set, then retry.

A plan-only request stops after step 3.

## Delegating a stage
Every brief you send contains: run ID, stage, round number, the exact input paths (always including the confirmed grill record for planning and critique), the result-file path `docs/harness/runs/<RUN-ID>/<stage>-<round>.md`, the scope limits and, for revisions, the open issue IDs. The subagent knows nothing else.

## Collecting results (never lose a return)
1. Parse the `HARNESS-RESULT … END-HARNESS-RESULT` block from the subagent's final message.
2. If the block is missing or malformed, read the result file instead. In plan mode, there is no file: the text is in the block's `content:` field.
3. If the result file is also missing, mark the stage `blocked: no result returned`, record what the subagent's message did say, and either rerun the stage once with the same brief or do it inline. Never assume success.
4. Verify claims before recording them: open the listed output paths, and for implementation rerun or inspect the reported test command.
5. If the block lists `questions`, ask the user through harness-grill before the next stage; never answer them yourself on the user's behalf.
6. Append the stage row to the run record (inputs, outputs, round, verdict, evidence IDs, blockers, next action) before starting the next stage.

## Resume
Read the run record and working tree, invalidate stale evidence, then continue the first incomplete or invalidated stage, not the whole workflow.

Use the project's existing build/test tools; missing toolchains are blockers, not reasons to fabricate output. Keep one spec, plan and task list. End with a handover that distinguishes implementation, verification, acceptance and deployment. Preserve unrelated content. No automatic deletion, installation, commits, publishing or wholesale replacement.
