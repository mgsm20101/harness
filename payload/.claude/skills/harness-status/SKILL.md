---
name: harness-status
description: "Use when asked for progress, what is done or left, blockers or readiness (وصلنا لفين, خلص إيه, فاضل إيه, إيه المشاكل المفتوحة)."
---

# harness-status

From the repository root, read `.claude/harness/POLICY.md` before changing governance records. Treat user arguments as task context, not permission to run arbitrary commands.

Read registry and relevant evidence. Separate verified, reported and unknown progress. Read failed/not-run evidence as well as passing evidence; identify stale revisions. Update STATUS.md only when a saved report is requested or part of an authorized workflow, timestamp it and cite record IDs. Do not infer percentages from file counts or call a feature complete because tasks are checked. Return active work, blockers, decision changes and next actions with owners. List open bugs (`kind: bug`, status open, triaged or fixing) grouped by severity, critical first, with their age. Run `python .claude/harness/tools/validate.py --audit` and report its missing pieces, security findings and top actions; it is read-only and prints no secret values.

Use `.claude/harness/templates/status.md` when creating a new record. Registry fields and states are specified in `.claude/harness/POLICY.md`. For existing skills and document paths use `.claude/harness/INTEGRATION.md`.

Validate with `python .claude/harness/tools/validate.py --root .`. Report changed paths, record IDs, observed validation result and remaining gaps. Preserve user scope and existing project rules. Never replace existing files wholesale or delete artifacts automatically. Targeted edits within authorized scope are allowed after reading the current content.


## Workflow integration
Report actual stage states from the workflow record and separate observed checks from planned work.
