---
name: harness-plan
description: "Use when the user asks to plan (plan this, خطط, اعمل خطة), or when turning a feature request into a standalone specification, implementation plan and traceable tasks, or repairing existing planning documents. Switches to plan mode, starts with harness-grill, and shows the plan for approval before writing anything."
---

# harness-plan

For planning or inspection only, use **draft-only** mode. This overrides every later write instruction, including nested skills. Return the draft in chat. Save only when the approved scope permits persistence. Implementation needs its own authority.

Read `.claude/harness/POLICY.md` and the relevant existing project instructions first.

Use one `input_id` per input (answers, spec, plan, tasks, prior issues and revision brief). Pass `content:` for drafts or `path:` for existing files. Resolve IDs each round and preserve question and issue IDs. In draft-only mode only, subagents must set `result_file: none` and `outputs: none`. Return the full result under `content:` even when blocked. In that mode never attempt a file write, including on failure. This overrides all file steps below. The main session presents a human-readable plan without internal result blocks.

## Plan mode: think first, write after approval
When the user asks for a plan, planning runs in the tool's plan (read-only) mode. The plan is shown to the user, and nothing is written until they approve it.

- **Claude Code**
  1. If the session is not in plan mode yet, call `EnterPlanMode` before step 0. If it is listed as deferred, load it with ToolSearch (`select:EnterPlanMode,ExitPlanMode`). If the user declines the switch, continue in normal mode and still show the plan for approval before writing.
  2. In plan mode, read code and documents, when needed grill the user with `AskUserQuestion`, and run the SWOT loop (harness-refine). Subagents return their text in the HARNESS-RESULT block (`content:`) because they cannot write either.
  3. Show the plan with `ExitPlanMode`, using the layout in `.claude/harness/templates/plan-review.md`. The user approves it or asks for changes. On changes, stay in plan mode, revise, and show it again.
  4. After approval with save authorization, write the confirmed records in this order: grill record, spec, plan, tasks, refinement rounds. The spec, plan and tasks go in `docs/features/<FEAT-ID>-<short-name>/`; the rest goes in `docs/.records/runs/<RUN-ID>/` (POLICY.md → Where files go). Then register them (harness-feature), and only then continue to implementation if the request allows it.
- **Antigravity:** ask the user to switch the conversation to Planning mode, grill with `ask_question`, and present the plan as the implementation plan artifact in the plan-review layout. Write nothing until the user approves it.
- **Other tools (Codex and others; see `.claude/harness/AGENTS-COMPAT.md`):** if the tool has a plan or read-only mode, ask the user to switch to it (or switch yourself if the tool allows). Otherwise follow the same gate yourself: write no files, show the plan in the plan-review layout, and wait for an explicit "approved" / "موافق" before writing.
- **As a subagent:** you never switch modes. Follow your brief; if you cannot write, return the full text under `content:`.

Showing a plan is not approval. Silence, or "looks interesting", is not approval. Design approval alone does not expand the requested scope. If saving was excluded, keep the approved design in chat.

0. Behavior changes are never chores, even when the request is plan-only. Classify the proposed change using WORKFLOW.md. For a clear `chore` skip the interview and SWOT, present a brief plan for approval. Otherwise understand before planning. In the main session, run harness-grill first unless a confirmed grill record for this scope already exists and nothing material has changed since. Planning never starts on an unanswered branch that would change the plan. As a subagent you cannot ask the user: read the grill answers supplied in your brief and build only on its answers. List any new question in the `questions` field of your HARNESS-RESULT, never guess it.
1. Inspect existing requirements, architecture, code, project rules and the lessons in `docs/.records/LESSONS.md` whose scope matches; each such rule is a requirement of the plan. Reuse canonical documents; do not create a competing plan. Take business outcome, users, scope, exclusions and assumptions from the grill record, citing its `Q-` IDs; mark grill assumptions as assumptions in the spec.
2. Write measurable acceptance criteria and edge cases as requirement IDs. Include relevant failure cases, permissions, data constraints and nonfunctional expectations without inventing requirements. Separate proposals from accepted scope.
3. Compare practical approaches where a real tradeoff exists. Choose the smallest approach meeting the requirement; explain rationale, affected files, dependencies, migration/rollback needs and risks. Record costly architectural decisions through harness-adr.
4. Apply the risk matrix in WORKFLOW.md to the change and each task. Identify ownership, dependencies, affected paths, observable acceptance and the exact verification command. Keep proposed classifications in the draft until authorized. Produce a canonical plan and ordered tasks using the bundled feature, requirement, plan and task templates. Each task identifies requirement IDs, concrete affected paths, completion criteria and relevant checks. Split into verifiable increments; include regression and integration checks where the change warrants them.
5. Perform a consistency pass: every requirement has a task and verification method; tasks stay within scope; terminology, interfaces and dependencies agree. Report unresolved conflicts. Register links through harness-feature. Do not call planning evidence of implemented behavior.
6. Present the plan for approval using `.claude/harness/templates/plan-review.md` (through `ExitPlanMode` in Claude Code). Do not write the documents of steps 4-5 before approval; in plan mode keep them as drafts inside the plan.
7. Hand off the canonical paths to harness-implement only when execution is within the user's request. Preserve already accepted decisions; update them only for a documented reason.

Preserve unrelated content. Record actual evidence and remaining gaps. No automatic deletion, installation, commits, publishing or wholesale replacement.
