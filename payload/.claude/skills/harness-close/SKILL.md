---
name: harness-close
description: "Use when evaluating feature completion, accepting closure or reopening a previously closed feature (اقفل الميزة, خلصنا منها, افتحها تاني)."
---

# harness-close

From the repository root, read `.claude/harness/POLICY.md` before changing governance records. Treat user arguments as task context, not permission to run arbitrary commands.

Read every in-scope requirement, task, evidence record and relevant review. Run `validate.py --strict` with `--base <trusted full commit ID>` where historical closures exist. Confirm the recorded snapshot and required evidence fields. Record an empty blocking_findings list only after actual resolution. For work using the M4 workflow fields, check every task and the integrated review record before acceptance. Record a scoped exception only with the actual approver. Check POLICY.md closure rules, actual acceptance coverage, revision freshness, unresolved findings, documentation and approval authority. If anything is missing, leave feature verifying or blocked and provide a gap list; never fabricate evidence to close it. Prepare closure with requirement-to-evidence table, risk dispositions and release state. Only record accepted when acceptance is supported by project policy and actual decision. Link feature, evidence and closure; update state and status, then validate again. Reopen with a new revision and reason while retaining old closure history.

Use `.claude/harness/templates/closure.md` when creating a new record. Registry fields and states are specified in `.claude/harness/POLICY.md`. For existing skills and document paths use `.claude/harness/INTEGRATION.md`.

Validate with `python .claude/harness/tools/validate.py --root .`. Report changed paths, record IDs, observed validation result and remaining gaps. Preserve user scope and existing project rules. Never replace existing files wholesale or delete artifacts automatically. Targeted edits within authorized scope are allowed after reading the current content.


## Workflow integration
Inspect the workflow log and harness-review findings. Require current acceptance evidence and disposition of blocking findings. If missing, keep the feature open; do not restart unrelated stages.
