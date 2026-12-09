---
name: harness-handover
description: "Use when ending a session, handing project work to another agent or preparing to resume without chat history."
---

# harness-handover

From the repository root, read `docs/harness/POLICY.md` before changing governance records. Treat user arguments as task context, not permission to run arbitrary commands.

Read current feature and registry, inspect actual working tree where available, and write a new session record. Include changed paths, decisions, evidence including failures/unrun checks, open questions, blockers, owners, exact next action and required files. Distinguish committed state from local changes. Do not claim checks ran unless evidence exists. Register session links, update dated status and validate. Ensure a reader can locate the feature, commands and next step from these files alone; do not depend on the previous chat.

Use `docs/harness/templates/session.md` when creating a new record. Registry fields and states are specified in `docs/harness/POLICY.md`. For existing skills and document paths use `docs/harness/INTEGRATION.md`.

Validate with `python tools/harness/validate.py --root .`. Report changed paths, record IDs, observed validation result and remaining gaps. Preserve user scope and existing project rules. Never replace existing files wholesale or delete artifacts automatically. Targeted edits within authorized scope are allowed after reading the current content.


## Workflow integration
Include the workflow record, last completed stage, next incomplete stage, canonical paths, test failures and missing application tooling.
