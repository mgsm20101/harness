---
name: harness-refine
description: "Use when iterating a plan to a final version: write the plan, critique it with SWOT, fix the issues and repeat until no critical or high issue remains, the round limit is reached or the user accepts."
---

# harness-refine

Read `docs/harness/POLICY.md` and the relevant existing project instructions first. Run this from the main session: it is the orchestrator and delegates each step to a subagent (see harness-workflow). If a subagent is unavailable, perform that step inline by following the same instructions and label it `mode: inline`; an inline critique is a self-review and must be labelled so.

## Loop
Defaults by change class (WORKFLOW.md): `major` and `feature` at most 3 rounds, `small` 1 round, `chore` none, unless the user sets another limit. Round numbers start at 1.

0. **Grill** — before round 1 the main session runs harness-grill with the user until the shared understanding is confirmed; its record path goes into every planner and critic brief.
1. **Plan** (round 1) — harness-planner writes the canonical spec, plan and tasks following harness-plan. If it returns `questions`, grill the user on them before continuing.
2. **SWOT** — harness-critic critiques the current plan and returns `verdict` plus open issues `ISS-<round>-<nn>` with severity.
3. **Decide**
   - `converged` (no critical/high issue open) → stop and go to Finish.
   - round limit reached → stop; list every open issue to the user and ask to accept the risk, raise the limit or change scope. Never call the plan final while a critical issue is open without the user's explicit acceptance.
   - otherwise → next round.
4. **Revise** — harness-planner receives the open issue IDs and the critique result file, updates the plan and states for each issue: addressed, or rejected with a reason. Rejected critical/high issues, and any issue whose fix depends on a business decision, go to the user through harness-grill (critique follow-up depth, record `grill-<round>.md`); do not loop on them silently or let the planner guess.
5. Return to step 2 with round + 1. The critic re-checks every earlier issue as well as the new plan.

Stop early when a round produces no change in the open issue set: report the stall instead of repeating it.

## In plan mode
When the loop runs in plan mode (harness-plan), nothing is written during the rounds. The planner returns the full spec, plan and tasks under `content:`, and the critic returns its SWOT and issues under `content:`. You keep the current draft and every round's issue table in the plan file. After the user approves the plan through `ExitPlanMode`, write the round records listed below.

## Records
Each round writes `docs/harness/runs/<RUN-ID>/plan-<round>.md` and `docs/harness/runs/<RUN-ID>/critique-<round>.md` (template: `docs/harness/templates/refinement.md`). The run record keeps one row per round: open issues by severity, resolved IDs, verdict. Accepted risks are recorded with who accepted them and when. Earlier rounds are kept, never overwritten.

## Finish
Show the final plan to the user in the `docs/harness/templates/plan-review.md` layout (through `ExitPlanMode` in plan mode). Include the number of rounds, issues resolved, issues accepted as risk, and the final SWOT summary. Writing and implementation wait for the user's approval. Planning is not evidence of implemented behavior. Proceed to implementation only if the request authorizes it.

Preserve unrelated content. No automatic deletion, installation, commits, publishing or wholesale replacement.
