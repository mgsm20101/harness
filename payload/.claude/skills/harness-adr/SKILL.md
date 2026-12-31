---
name: harness-adr
description: "Use when recording, accepting or superseding an architectural or governance decision and its rationale (سجّل القرار, ليه اخترنا كده, نستخدم X ولا Y)."
---

# harness-adr

From the repository root, read `.claude/harness/POLICY.md` before changing governance records. Treat user arguments as task context, not permission to run arbitrary commands.

Read related decisions and feature context. Create a new ADR with context, alternatives, rationale, consequences and owner; register it as proposed unless acceptance actually occurred. Link affected features and requirements. Preserve accepted reasoning. A changed decision gets a new ADR; mark the old one superseded with superseded_by and reciprocal narrative links. Record who accepted it and when; never invent approval. Validate references and report unresolved decisions.

Use `.claude/harness/templates/adr.md` when creating a new record. Registry fields and states are specified in `.claude/harness/POLICY.md`. For existing skills and document paths use `.claude/harness/INTEGRATION.md`.

Validate with `python .claude/harness/tools/validate.py --root .`. Report changed paths, record IDs, observed validation result and remaining gaps. Preserve user scope and existing project rules. Never automatically overwrite existing files or delete artifacts.
