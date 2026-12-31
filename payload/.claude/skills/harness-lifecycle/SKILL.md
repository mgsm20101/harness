---
name: harness-lifecycle
description: "Use when organizing project artifacts, reviewing retention, superseding records or logically archiving completed documentation (نظّم المستندات, أرشف القديم)."
---

# harness-lifecycle

Set the optional registry `lifecycle` field to `archived` for logical archival, preserving workflow `status` such as closed or recorded. Closure checks still apply to archived features.

From the repository root, read `.claude/harness/POLICY.md` before changing governance records. Treat user arguments as task context, not permission to run arbitrary commands.

Inventory registered records and active inbound links. Identify duplicates by purpose, not filename alone; propose a canonical mapping. Use retained-in-place archived metadata, not physical moves. Do not archive an active dependency without documenting how consumers will resolve it. Supersession requires a real replacement and preserved history. No automatic deletion, overwrite or renaming. For requested physical reorganization or removal use the relocate-then-remove order in harness-sync. Validate references and report remaining unregistered files as candidates, never delete them.

Use `.claude/harness/templates/lifecycle.md` when creating a new record. Registry fields and states are specified in `.claude/harness/POLICY.md`. For existing skills and document paths use `.claude/harness/INTEGRATION.md`.

Validate with `python .claude/harness/tools/validate.py --root .`. Report changed paths, record IDs, observed validation result and remaining gaps. Preserve user scope and existing project rules. Never automatically overwrite existing files or delete artifacts.
