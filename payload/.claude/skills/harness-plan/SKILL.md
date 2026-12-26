---
name: harness-plan
description: "Use when the user asks to plan (plan this, خطط, اعمل خطة), or when turning a feature request into a standalone specification, implementation plan and traceable tasks, or repairing existing planning documents. Switches to plan mode, starts with harness-grill, and shows the plan for approval before writing anything."
---

# harness-plan

Read `docs/harness/POLICY.md` and the relevant existing project instructions first.

## Plan mode: think first, write after approval
When the user asks for a plan, planning runs in the tool's plan (read-only) mode. The plan is shown to the user, and nothing is written until they approve it.

- **Claude Code**
  1. If the session is not in plan mode yet, call `EnterPlanMode` before step 0. If it is listed as deferred, load it with ToolSearch (`select:EnterPlanMode,ExitPlanMode`). If the user declines the switch, continue in normal mode and still show the plan for approval before writing.
  2. In plan mode, read code and documents, grill the user with `AskUserQuestion`, and run the SWOT loop (harness-refine). Subagents return their text in the HARNESS-RESULT block (`content:`) because they cannot write either.
  3. Show the plan with `ExitPlanMode`, using the layout in `docs/harness/templates/plan-review.md`. The user approves it or asks for changes. On changes, stay in plan mode, revise, and show it again.
  4. After approval, write the confirmed records in this order: grill record, spec, plan, tasks, refinement rounds. Then register them (harness-feature), and only then continue to implementation if the request allows it.
- **Antigravity:** ask the user to switch the conversation to Planning mode, grill with `ask_question`, and present the plan as the implementation plan artifact in the plan-review layout. Write nothing until the user approves it.
- **Other tools (Codex and others; see `docs/harness/AGENTS-COMPAT.md`):** if the tool has a plan or read-only mode, ask the user to switch to it (or switch yourself if the tool allows). Otherwise follow the same gate yourself: write no files, show the plan in the plan-review layout, and wait for an explicit "approved" / "موافق" before writing.
- **As a subagent:** you never switch modes. Follow your brief; if you cannot write, return the full text under `content:`.

Showing a plan is not approval. Silence, or "looks interesting", is not approval. Only an explicit yes, or the plan-mode approval button, starts the writing.

0. Understand before planning. In the main session, run harness-grill first unless a confirmed grill record for this scope already exists and nothing material has changed since. Planning never starts on an unanswered branch that would change the plan. As a subagent you cannot ask the user: read the grill record named in your brief and build only on its answers. List any new question in the `questions` field of your HARNESS-RESULT, never guess it.
1. Inspect existing requirements, architecture, code, project rules and the lessons in `docs/harness/LESSONS.md` whose scope matches; each such rule is a requirement of the plan. Reuse canonical documents; do not create a competing plan. Take business outcome, users, scope, exclusions and assumptions from the grill record, citing its `Q-` IDs; mark grill assumptions as assumptions in the spec.
2. Write measurable acceptance criteria and edge cases as requirement IDs. Include relevant failure cases, permissions, data constraints and nonfunctional expectations without inventing requirements. Separate proposals from accepted scope.
3. Compare practical approaches where a real tradeoff exists. Choose the smallest approach meeting the requirement; explain rationale, affected files, dependencies, migration/rollback needs and risks. Record costly architectural decisions through harness-adr.
4. Produce a canonical plan and ordered tasks using the bundled feature, requirement, plan and task templates. Each task identifies requirement IDs, concrete affected paths, completion criteria and relevant checks. Split into verifiable increments; include regression and integration checks where the change warrants them.
5. Perform a consistency pass: every requirement has a task and verification method; tasks stay within scope; terminology, interfaces and dependencies agree. Report unresolved conflicts. Register links through harness-feature. Do not call planning evidence of implemented behavior.
6. Present the plan for approval using `docs/harness/templates/plan-review.md` (through `ExitPlanMode` in Claude Code). Do not write the documents of steps 4-5 before approval; in plan mode keep them as drafts inside the plan.
7. Hand off the canonical paths to harness-implement only when execution is within the user's request. Preserve already accepted decisions; update them only for a documented reason.

Preserve unrelated content. Record actual evidence and remaining gaps. No automatic deletion, installation, commits, publishing or wholesale replacement.
