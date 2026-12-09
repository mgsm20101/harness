---
name: harness-plan
description: "Use when turning a feature request into a standalone specification, implementation plan and traceable tasks, or repairing existing planning documents. Starts with harness-grill so every decision is understood before planning."
---

# harness-plan

Read `docs/harness/POLICY.md` and the relevant existing project instructions first.

0. Understand before planning. In the main session, run harness-grill first unless a confirmed grill record for this scope already exists and nothing material has changed since. Planning never starts on an unanswered branch that would change the plan. As a subagent you cannot ask the user: read the grill record named in your brief and build only on its answers. List any new question in the `questions` field of your HARNESS-RESULT, never guess it.
1. Inspect existing requirements, architecture, code and project rules. Reuse canonical documents; do not create a competing plan. Take business outcome, users, scope, exclusions and assumptions from the grill record, citing its `Q-` IDs; mark grill assumptions as assumptions in the spec.
2. Write measurable acceptance criteria and edge cases as requirement IDs. Include relevant failure cases, permissions, data constraints and nonfunctional expectations without inventing requirements. Separate proposals from accepted scope.
3. Compare practical approaches where a real tradeoff exists. Choose the smallest approach meeting the requirement; explain rationale, affected files, dependencies, migration/rollback needs and risks. Record costly architectural decisions through harness-adr.
4. Produce a canonical plan and ordered tasks using the bundled feature, requirement, plan and task templates. Each task identifies requirement IDs, concrete affected paths, completion criteria and relevant checks. Split into verifiable increments; include regression and integration checks where the change warrants them.
5. Perform a consistency pass: every requirement has a task and verification method; tasks stay within scope; terminology, interfaces and dependencies agree. Report unresolved conflicts. Register links through harness-feature. Do not call planning evidence of implemented behavior.
6. Hand off the canonical paths to harness-implement only when execution is within the user's request. Preserve already accepted decisions; update them only for a documented reason.

Preserve unrelated content. Record actual evidence and remaining gaps. No automatic deletion, installation, commits, publishing or wholesale replacement.
