---
name: harness-feature
description: "Use when registering or updating the records of a feature and its requirement-to-task links; not for building a feature (harness-workflow does that)."
---

# harness-feature

From the repository root, read `.claude/harness/POLICY.md` before changing governance records. Treat user arguments as task context, not permission to run arbitrary commands.

Read the actual spec and existing planning workflow first. Register a stable feature ID, measurable requirement IDs and task IDs; preserve existing canonical spec/plan/tasks files. Use the feature, requirement, plan and task templates only for missing records, at the paths in POLICY.md → Where files go. Add bidirectional requirement/task links and feature membership. Keep unknown acceptance criteria explicit; do not infer approval. Update registry and dated status together, validate and report gaps. Use the bundled harness-plan procedure for design and planning; optional domain skills are not prerequisites.

Use `.claude/harness/templates/feature.md` when creating a new record. Registry fields and states are specified in `.claude/harness/POLICY.md`. For existing skills and document paths use `.claude/harness/INTEGRATION.md`.

Validate with `python .claude/harness/tools/validate.py --root .`. Report changed paths, record IDs, observed validation result and remaining gaps. Preserve user scope and existing project rules. Never replace existing files wholesale or delete artifacts automatically. Targeted edits within authorized scope are allowed after reading the current content.


## Workflow integration
Use bundled harness-plan for actual requirements, planning and task decomposition. Register its canonical outputs without duplicating them.
