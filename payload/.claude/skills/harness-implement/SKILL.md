---
name: harness-implement
description: "Use when implementing an already approved plan or task, or fixing a defect whose cause is known (نفّذ الخطة, ابدأ التنفيذ), with evidence-based testing. A new request without a plan goes to harness-workflow."
---

# harness-implement

Read `.claude/harness/POLICY.md` and the relevant existing project instructions first.

Read the canonical plan/tasks and actual affected code. Select one task with linked requirements, acceptance criteria, affected files and verification command. Check dependencies and inspect project test commands and current failures. If the diff needs to exceed approved scope, stop the affected task and obtain authorization for the revised scope. Do not infer commands from the stack name alone.

## Defect diagnosis
Capture full error, reproduction, expected/actual behavior, relevant data, environment and recent changes. Reproduce and minimize the failure. Trace the failing path and form a falsifiable root-cause hypothesis; inspect or instrument the boundary that can distinguish it. Change one hypothesis at a time. Consult authoritative library documentation or issues when an external behavior is uncertain and network access is available. Record unavailable research honestly. Do not apply speculative fixes before understanding the cause.

## Three attempts, then stop
The same failure gets at most **3 fix attempts**. Count an attempt each time you change code and rerun the failing check. After the third failed attempt:
1. Stop changing code.
2. Mark the task `blocked`.
3. Report to the user: the failure, the three hypotheses tried, what each showed, and what you would try next.
4. Suggest `/harness-learn`.

A new, different failure starts its own count. Run `python .claude/harness/tools/check.py` for the project's listed checks; in Claude Code, a Stop hook can run it for you (see `.claude/harness/settings.harness.json`).

## Smallest safe change
- Change only the lines the task needs. Do not rewrite a file, rename, reformat or upgrade on the way.
- Do not remove code, data, a test or a file to make a failure disappear. If you do not know why something is there, look at its history (`git log -S`, callers) or ask.
- Commands that destroy work are refused or ask the user (`.claude/harness/tools/danger.py`). Say exactly what would be lost, and do not look for another way to do a refused action.

## Pages
When the task creates a page or changes how one looks, follow the rules in harness-ui, including the desktop and phone screenshots before the task is done.

## Red → green → refactor

Run a baseline check first and separate unrelated failures from the target assertion. Capture the exact failing assertion or symptom and the test ID. Import, setup, dependency, timeout and environment errors leave the check blocked. Use the same verification command and test ID in the red and green evidence, recording both snapshots and linking them both ways to the task. For an authorized exception record the actual reason and approver. For an important behavior, temporarily alter it in an isolated fixture to show the test fails, then verify the restored case. Preserve user files and record the negative control separately.
For behavior changes, write a meaningful test that fails for the intended missing behavior; run it and record the observed failure. For bugs, demonstrate a regression test before the fix where the environment permits. Implement the smallest change, run the focused test, then refactor with checks still passing. Record red and green results separately at their actual revisions. Do not weaken assertions, skip tests or invent a pre-change failure. If code already exists, report that a red-first history was not observed.

Choose behavior-focused tests at the appropriate unit/integration/acceptance level, including relevant edge and failure cases. Avoid tests that merely duplicate implementation. For documentation or nonbehavior changes where an automated failing test adds no value, record the reason and use appropriate structural/manual checks. If the environment prevents required execution, mark verification blocked and preserve the exact next command; do not claim completion.

After each task, check acceptance and engineering quality, including silent failures. After collecting tasks run integration tests over module interactions and review the entire diff. Inspect the diff, run checks relevant to affected areas and the project's required suite, capture exit codes and test results/counts, and record failures or unrun checks. Ensure the intended tests actually ran. Update task progress only against evidence. Use harness-review, then fresh final-revision evidence before harness-close. An initial baseline failure remains visible; do not silently classify it as unrelated.

Preserve unrelated content. Record actual evidence and remaining gaps. No automatic deletion, installation, commits, publishing or wholesale replacement.
