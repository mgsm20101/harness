---
name: harness-grill
description: "Use when about to plan a feature, project or change, or whenever a plan rests on unclear decisions: interview the user one question at a time, asking the why behind every requirement and walking every branch of the decision tree until the project is fully understood. Also when the user says grill me, اسألني, or wants their idea stress-tested."
---

# harness-grill

Read `.claude/harness/POLICY.md`, `docs/.records/PROJECT-MAP.md` (if present) and the project's own instructions first. This skill also works in a project without the harness: then skip the harness files and, at the finish, save the summary where the user asks (or keep it in the conversation) instead of the run folder and registry.

Run this skill in the main session only. Subagents cannot talk to the user, so they never grill. They list their open questions in their HARNESS-RESULT block instead, and the main session asks them here.

## Goal
Reach a shared, complete understanding before anything is planned. That means every decision is known: what is being built, why, for whom, within which limits, and how anyone will know it worked. Nothing is left to be guessed later by a planner or an implementer.

## How to ask
1. **One question at a time.** Wait for the answer before asking the next. Never send a questionnaire.
2. **Recommend.** Every question carries your recommended answer, the reason for it, and what changes in the plan depending on the answer. The user can reply "ok" to accept it.
3. **Ask the why behind everything.** For each requirement, feature or constraint the user states, ask why until you reach a business outcome or a hard constraint (law, contract, platform, deadline). A requirement with no reason behind it is a candidate for cutting; say so.
4. **Make vague words measurable.** Words like "fast", "simple", "secure", "all users", "real-time" and "scalable" always get a follow-up that turns them into a number, a list or a rule.
5. **Walk the tree in order.** Settle parent decisions before their children; for example, who the users are comes before what each role may do. When an answer opens new branches, add them. When it makes others irrelevant, close them and say why.
6. **Look before you ask.** If the code, the project map or existing documents can answer a question, look there first. Report what you found with its path. Ask only to confirm a decision, never to have the user recite facts you could read.
7. **Challenge politely.** Point out contradictions with earlier answers, with the code, or with project rules as soon as you see them, and ask which one wins.
8. **Respect the user's limits.** "You decide" or "كمّل انت" records your recommendation as an assumption, marked so the SWOT critic can challenge it later. "Enough" or "كفاية" stops the interview: list the branches still open and record them as assumptions or as deferred, each with an owner.

Ask in the user's language. Keep code, paths and technical terms in English.

## Show questions as choices
When a question has a known set of answers, the user picks; they do not type.
- **Claude Code:** use the `AskUserQuestion` tool. It shows clickable options, works in plan mode, and always adds an "Other" box for a free answer. If it is listed as deferred, load it first with ToolSearch (`select:AskUserQuestion`).
  - 2 to 4 options per question. The recommended option goes first, with "(Recommended)" at the end of its label. Each option's description says what it changes in the plan.
  - `multiSelect: true` when several answers can hold together (which roles, which platforms, which integrations). `multiSelect: false` when exactly one must win (rollout style, data owner, yes/no).
  - `header`: a short chip of 12 characters at most naming the branch, such as `Scope`, `Roles` or `Rollout`.
  - Use `preview` to compare concrete options side by side: screen layouts, API shapes, data models, code snippets.
  - One question per call is the default. Up to 4 per call only when they are independent siblings on the same branch, where no answer changes another question.
  - Write each question so it stands alone. The dialog may hide earlier messages, so name the thing being decided inside the question.
- **Open questions** (the why, numbers, names, free description): ask in plain text, with your recommended answer.
- **Antigravity:** use the `ask_question` tool with the same rules (options, recommended first, `is_multi_select` for answers that hold together).
- **Other tools (Codex and others):** use the tool's own question or choice UI if it has one. Otherwise write numbered options, mark the recommended one, and say "reply with the number, several numbers, or your own answer".

## Branches to cover
Skip a branch only when it truly does not apply, and record why.

- **Purpose:** the problem, who has it today, the business outcome, and the success metric with its number.
- **Users and roles:** who uses it, what each role may see and do, and who must not.
- **Scope:** what is in, what is explicitly out, and what is for later.
- **Current state:** existing behaviour and code that this touches (from the project map), and what must keep working.
- **Data:** entities, sources, volumes, validation rules, migration of existing data, retention and deletion, and personal or sensitive data.
- **Flows:** the main path step by step, then edge cases, failure cases, concurrency, and what the user sees when things go wrong.
- **Integrations:** external systems, APIs, auth, notifications, and their failure behaviour.
- **Non-functional:** performance targets, security, privacy, availability, accessibility, languages and RTL, devices.
- **Constraints:** deadline, budget, mandated technologies, compliance, team skills.
- **Compatibility:** does anything existing users, callers, data or configs rely on change or disappear? The answer confirms the change class (`major` if yes).
- **Delivery:** rollout (flag, phased, big bang), rollback, monitoring, documentation and training.
- **Acceptance:** how each requirement will be demonstrated, and who accepts it.
- **Ownership:** who decides when there is a conflict, and who owns follow-ups.

## Depth by request
- **New project or major feature:** all branches.
- **Small change or bug fix:** purpose, current state, the affected flow, acceptance, plus any branch the change actually touches. Say that the other branches were skipped and why.
- **Critique follow-up (from harness-refine):** only the SWOT issues that need a user decision, one at a time.

## Finish
1. Summarize the shared understanding in short sections: outcome, users, scope in/out, key decisions, assumptions, deferred items. Ask the user to confirm it or correct it.
2. In draft-only or plan mode keep answers with IDs in chat and skip registration. Only with save authorization after planning, or for an explicitly requested standalone record, write `docs/.records/runs/<RUN-ID>/grill.md` (or `grill-<round>.md` for critique follow-ups) from `.claude/harness/templates/grill.md`. Use one row per question, with IDs `Q-<nn>`. Each answer records its source: the user, a code path, or an assumption.
3. Only after saving, register it as `kind: document` linked to the feature. The planner reads it, and requirements cite the `Q-` IDs they come from.

Planning starts only after the user confirms the summary, or explicitly accepts the open items as assumptions.

Preserve unrelated content. No automatic deletion, installation, commits, publishing or wholesale replacement.
