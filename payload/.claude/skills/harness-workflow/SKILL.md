---
name: harness-workflow
description: "Use when the user wants something built or changed. The default entry for any request to build or change something, even when the user names no skill: a new capability (ضيف, اعمل, عايز, add, build), a change in behavior (غيّر طريقة, عدّل الحساب), a whole system in stages (عايز نظام كامل), a task for later (بعدين نعمل), or continuing earlier work (كمّل, resume). Chooses the route by size and risk, then runs it: questions, plan, approval, implementation, tests, review, closure and release. Not for a question, a broken behavior (harness-bug) or a text-only edit."
---

# harness-workflow

For planning or inspection only, use **draft-only** mode. This overrides every later write instruction, including nested skills. Keep run, classification, interviews and stage results in chat through step 3. Apply this on resume too. If told to stop after a denial, report it immediately without retrying or delegating.

Read `.claude/harness/POLICY.md`, `.claude/harness/WORKFLOW.md` and the relevant existing project instructions first. This harness is self-contained: do not discover, install or invoke Spec Kit or Superpowers.

## Choose the route first
Work out what the user wants from their own words and the project. They do not have to name a skill or a class.

| The request | Route |
|---|---|
| New capability or changed behavior | the full run below |
| A whole system, or more than one independently useful result | write the stages in `docs/ROADMAP.md` (`.claude/harness/templates/roadmap.md`), each with a result the user can see; get the split approved; then run only the first stage |
| "Later", "after this", "next version" | one row under Later in `docs/ROADMAP.md`, tell the user it is noted, and stop. No spec and no code |
| Something broken | harness-bug |
| Only a plan | harness-plan, and stop after approval |
| Text, name, comment or format, no behavior change | make the edit, run the checks, report. No interview, no records |
| Progress | harness-status |
| Question | answer it |

- Clear: say your understanding in one line ("Understood: a new PDF export for reports") and continue.
- Two readings that lead to different work, for example a small label or a whole feature: ask one question with choices, recommended first. One question, not a list; the interview comes later if the route needs it.
- Look in the code and the records before asking. Never ask what they answer.
- If the user corrects the route, switch at once and keep the answers you have.
- Two requests in one message: name both, do the one that unblocks the other first.

## You are the orchestrator
The main session that runs this skill is the only orchestrator. Subagents cannot start other subagents, so never ask one to coordinate the workflow. You own the run record, the registry and every user-facing decision; subagents do one stage each and return.

Bundled subagents in `.claude/agents/` (Antigravity: `.agents/agents/`, started with `invoke_subagent`; Codex and other agents: none, run each stage inline and label it):

| Stage | Subagent | Writes |
|---|---|---|
| plan / revise | harness-planner | spec, plan, tasks |
| SWOT critique | harness-critic | result file only |
| implement | harness-implementer | code and tests in task scope |
| review | harness-reviewer | result file only |

If a subagent is not available in this session (not listed, or the Agent tool is missing), do that stage yourself by following the named SKILL.md, and record `mode: inline` for the stage. Do not stop the workflow for that reason. For any other tool a skill names that your agent does not have, use the equivalent in `.claude/harness/AGENTS-COMPAT.md`.

## Run
1. Start: follow harness-start. Read the rows of `docs/.records/LESSONS.md` whose scope matches the request: each `rule` is a requirement, each `hint` is advice. Establish scope, current revision, working-tree state and the next incomplete stage. Use draft-only discovery until authorized.
2. Classify: decide the change class (`major`, `feature`, `small`, `chore`) from the request and the code it touches, using the table in WORKFLOW.md. Tell the user the class and its reason in one line. Keep the proposed class in the draft. Keep class for compatibility and release. Select the risk workflow in WORKFLOW.md and use the highest route across affected tasks for review. Fast may skip interviews and critique for clear nonbehavioral work. Standard starts with one focused critique. Strict requires impact, rollback and independent review or an approved exception.
3. Grill, plan and refine in plan mode (harness-plan → Plan mode). Show the final plan with the plan-review layout, and write nothing until the user approves. Behavior changes are never chores, even when the request is plan-only. Classify the proposed change using WORKFLOW.md. For a clear `chore` skip the interview and SWOT, show a brief plan and keep the approval gate. Otherwise first interview the user with harness-grill (you, the main session, ask; subagents never do), then run the loop in `.claude/skills/harness-refine/SKILL.md` (plan → SWOT → revise) until it converges, reaches its round limit or the user accepts. For a bug, first inspect or draft it with harness-bug, then begin with the diagnosis procedure in harness-implement, then refine the fix plan the same way.
   - After save authorization and plan acceptance, reread registry.json (create it from `.claude/harness/templates/registry.json` if there are no records yet), check for concurrent changes and duplicate IDs. Create or reopen the run from `.claude/harness/templates/workflow-run.md` at `docs/.records/runs/<RUN-ID>/run.md` (RUN-ID = DOC ID). Register once, reconcile temporary IDs and persist only authorized records. Stop here for save-only requests.
4. Implement: only when the user's request authorizes code changes. Use one authorized task at a time. Delegate only independent units with known dependencies and clear path ownership, when the user and tool allow it. Otherwise proceed inline.
   - The same failure gets at most 3 fix attempts (harness-implement → "Three attempts, then stop"). Then mark the task `blocked`, report to the user, and suggest `/harness-learn`.
5. Review each completed task and then the combined change with harness-review. Delegate only when authorized and available. Record the real reviewer mode. On `changes-required`, send the findings back to harness-implementer, then review again. After at most 3 review rounds on the same finding, escalate to the user. For `major`, once the review is `ready`, run one confirmation review with a second, fresh harness-reviewer (reviewer B, findings prefixed `B-`); a critical or high B finding goes back to implementation.
6. Verify and close yourself with harness-evidence and harness-close.
7. Release: when the user wants to ship, or the project releases per feature, run harness-release. It bumps the version by class, writes the CHANGELOG and asks before any tag. Otherwise the closed feature waits for the next release.
8. Hand over with harness-handover. If a bug was fixed, a check failed three times, or review found a repeated mistake, suggest `/harness-learn`.

Context: at stage boundaries (after the plan is approved, and before review) suggest `/compact` to the user. With the hooks installed, the run and its next stage come back afterwards; without them, reread the run record. Code edits go through the fact gate (`.claude/harness/tools/hooks.py`): give the 4 facts it asks for, for the whole file set, retry only if authorized and no stop condition applies.

A plan-only request stops after step 3.

## Delegating a stage
Use one `input_id` per input (answers, spec, plan, tasks, prior issues and revision brief). Pass `content:` for drafts or `path:` for existing files. Resolve IDs each round and preserve question and issue IDs. In draft-only mode only, subagents must set `result_file: none` and `outputs: none`. Return the full result under `content:` even when blocked. In that mode never attempt a file write, including on failure. This overrides all file steps below. The main session presents a human-readable plan without internal result blocks.

Include stage, temporary or registered run ID, round, scope and open issues. Only for authorized file output, give the result path `docs/.records/runs/<RUN-ID>/<stage>-<round>.md`.

## Collecting results (never lose a return)
1. Parse the `HARNESS-RESULT … END-HARNESS-RESULT` block from the subagent's final message.
2. If the block is missing or malformed, read a result file only in file mode. In draft-only mode missing content or a malformed block goes directly to step 3.
3. If the result file is also missing, mark the stage `blocked: no result returned`, record what the subagent's message did say, and either rerun the stage once with the same brief or do it inline. Never assume success.
4. Verify claims before recording them: open the listed output paths, and for implementation rerun or inspect the reported test command.
5. If the block lists `questions`, ask the user through harness-grill before the next stage; never answer them yourself on the user's behalf.
6. In draft-only mode retain the row in chat. With save authorization append the stage row to the run record (inputs, outputs, round, verdict, evidence IDs, blockers, next action) before starting the next stage.

## Resume
Read the run record and working tree, invalidate stale evidence, then continue the first incomplete or invalidated stage, not the whole workflow.

Use the project's existing build/test tools; missing toolchains are blockers, not reasons to fabricate output. Keep one spec, plan and task list. End with a handover that distinguishes implementation, verification, acceptance and deployment. Preserve unrelated content. No automatic deletion, installation, commits, publishing or wholesale replacement.
