---
name: harness-refine
description: "Use when iterating a plan to a final version: one agent plans, a separate critic agent reviews it with SWOT and writes a revision brief, the planner fixes, and the loop repeats up to 5 rounds. At the end the remaining weaknesses are explained by type and the user accepts them or asks for extra rounds."
---

# harness-refine

Read `.claude/harness/POLICY.md` and the relevant existing project instructions first. Run this from the main session: it is the orchestrator and delegates each step to a subagent (see harness-workflow). If a subagent is unavailable, perform that step inline by following the same instructions and label it `mode: inline`; an inline critique is a self-review and must be labelled so.

Use one `input_id` per input (answers, spec, plan, tasks, prior issues and revision brief). Pass `content:` for drafts or `path:` for existing files. Resolve IDs each round and preserve question and issue IDs. In draft-only mode only, subagents must set `result_file: none` and `outputs: none`. Return the full result under `content:` even when blocked. In that mode never attempt a file write, including on failure. This overrides all file steps below. The main session presents a human-readable plan without internal result blocks.

## Loop
Two different agents do the work: harness-planner writes and revises, harness-critic reviews. The critic never revises the plan and the planner never judges its own plan. This replaces copying a plan between two chat tools by hand.

Round limit by change class (WORKFLOW.md): `major` and `feature` at most **5 rounds**, `small` 1 round, `chore` none. The user may set a lower limit. A higher limit only comes from extra rounds the user asks for at Finish. Round numbers start at 1.

Behavior changes are never chores, even when the request is plan-only. Classify the proposed change using WORKFLOW.md. For a clear `chore` skip the interview. At a zero budget return the draft for approval immediately without dispatching a planner or critic. Resolve material ambiguity before approval.

0. **Grill** — before round 1 the main session runs harness-grill with the user until the shared understanding is confirmed; include the confirmed answers in each planner and critic brief.
1. **Plan** (round 1) — harness-planner writes the canonical spec, plan and tasks following harness-plan. If it returns `questions`, grill the user on them before continuing.
2. **Critique** — harness-critic reviews the current plan with SWOT and returns:
   - `verdict`;
   - open issues `ISS-<round>-<nn>`, each with a severity and a weakness type (see "Weakness types");
   - a **revision brief**: a ready-to-use instruction for the planner that lists each open critical and high issue with the exact change that closes it and how the critic will check it next round.
3. **Decide**
   - round limit reached → go to Finish before dispatching any further critic. For `major` without a clean B verdict report **confirmation pending**, request an explicit extension and never claim confirmation.
   - `converged` (no critical or high issue open) → for `major`, run the **confirmation pass** below once; otherwise go to Finish.
   - stall (any class): the open critical/high issues point at the same locations with the same types as last round, whatever their IDs → go to Finish and say the loop is stuck and why. Do not repeat a round that changes nothing.
   - otherwise → Revise.
4. **Revise** — harness-planner receives the revision brief and critique by ID. It updates the plan and states for each issue: addressed (and where), or rejected with a reason. Rejected critical/high issues, and any issue whose fix depends on a business decision, go to the user through harness-grill (critique follow-up depth, record `grill-<round>.md`); do not loop on them silently or let the planner guess.
5. Return to step 2 with round + 1. The critic re-checks every earlier issue as well as the new plan.

## Confirmation pass (`major` only)
When critic A says converged and budget remains, increment the round number and start a second harness-critic (critic B) with a fresh brief: the grill record and the current plan, not A's critiques. B reviews once. Its critical or high issues use the prefix `B-` (`B-ISS-<round>-<nn>`) and go back into the loop as a normal revision. Rounds used by B count toward the same limit. If B exhausts the budget with blocking findings, go to Finish with confirmation pending. B runs again only after A converges again with budget left. If B finds no critical or high issue, go to Finish.

Tell the user one line per round: `Round n/limit: open critical x, high y, medium z, low w; resolved: IDs`.

## Weakness types
Every issue has one type, so the user can accept or reject weaknesses by kind:
`security`, `data` (integrity, migration, loss), `correctness` (logic, edge cases), `performance`, `testing` (missing or weak checks), `scope` (creep, missing requirement), `maintainability` (complexity, duplication), `operations` (deploy, rollback, monitoring), `ux`, `dependency` (external services, libraries).

## Finish: explain the remaining weaknesses
Always run this step, whether the loop converged, hit the limit or stalled.

1. List every issue still open, grouped by type, then by severity. For each give, in plain words:
   - what the weakness is and where;
   - what can happen if it is left (impact and how likely);
   - what fixing it would cost (one more round, a scope change, or a business decision).
2. If no issue is open at all, say so and skip to step 4.
3. Ask the user, with clickable choices (`AskUserQuestion` in Claude Code, a numbered list elsewhere), first which weakness types to accept (multi-select, one option per type that has open issues), then what to do with the rest:
   - **Accept and finish** — the accepted issues are recorded as accepted risk.
   - **Extra rounds** — 1, 2 or 3 more rounds, aimed only at the types not accepted. After them, run Finish again. Each batch of extra rounds is asked for again; never continue on your own.
   - **Change scope** — move the weak part out of scope (to "Later") through harness-grill, then re-critique once.
   An open **critical** issue is never accepted as part of a type: ask about it by its ID on its own, and record the explicit answer. Without that answer the plan is not final.
4. Record the result: accepted issues with type, who accepted and when; extra rounds asked for; final verdict.

## In plan mode
When the loop runs in plan mode (harness-plan), nothing is written during the rounds. The planner returns the full spec, plan and tasks under `content:`, and the critic returns its SWOT and issues under `content:`. You keep the current draft and every round's issue table in chat. Only after approval and save authorization, write the round records listed below.

## Records
Each round writes `docs/.records/runs/<RUN-ID>/plan-<round>.md` and `docs/.records/runs/<RUN-ID>/critique-<round>.md` (template: `.claude/harness/templates/refinement.md`). The run record keeps one row per round: open issues by severity, resolved IDs, verdict. Accepted risks are recorded with their type, who accepted them and when. Earlier rounds are kept, never overwritten.

## Finish
Show the final plan to the user in the `.claude/harness/templates/plan-review.md` layout (through `ExitPlanMode` in plan mode). Include the number of rounds (and extra rounds), issues resolved, the remaining weaknesses by type with the user's decision on each, and the final SWOT summary. Writing and implementation wait for the user's approval. Planning is not evidence of implemented behavior. Proceed to implementation only if the request authorizes it.

Preserve unrelated content. No automatic deletion, installation, commits, publishing or wholesale replacement.
