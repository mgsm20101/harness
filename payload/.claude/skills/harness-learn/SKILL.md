---
name: harness-learn
description: "Use when a mistake should not happen again: after a bug is fixed, a review finds a problem, checks fail three times, the user corrects the agent, or the user says learn from this, سجّل درس, اتعلم من ده. Records a lesson in docs/.records/LESSONS.md and, with approval, promotes it to an enforced rule or check."
---

# harness-learn

The harness improves itself from its own mistakes. A lesson is one mistake turned into one rule that the next task reads before it starts.

Read `.claude/harness/POLICY.md`, `docs/.records/LESSONS.md` and the project's own instructions first. Run in the main session; only it can ask the user. Ask in the user's language. Use choices as described in harness-grill → "Show questions as choices".

## 1. Capture
Start from what happened in this session: the failed check, the bug, the review finding or the user's correction. Ask only for what is missing.
- **What went wrong:** one line, concrete, with a path or command.
- **Rule:** one line, an instruction for next time ("Run the migration test after editing `db/schema.sql`", not "be careful").
- **Scope** (single select): the paths or area it applies to (offer the areas in PROJECT-MAP.md), or `all`.
- **Enforced by** (single select, recommend the strongest that fits):
  - `check`: a command in `.claude/harness/checks.json` can catch it;
  - `validator`: a document rule `.claude/harness/tools/validate.py` can catch;
  - `policy`: a written rule in POLICY.md or the project's AGENTS.md / CLAUDE.md;
  - `none`: a note only.
- **Source:** the BUG, task, review or session ID.
- **Status:** new observations are `hint`. Propose promotion separately. Use a stable project-local source ID and record only the relevant sanitized observation.

## 2. Duplicates
Search LESSONS.md for the same rule and scope. Record a unique source once. Additional distinct sources update Seen and Last seen on the same row. An existing hint is never promoted by counting alone. If the user contradicts a lesson, set it to superseded and preserve its history.

## 3. Record
Preview with `python -B .claude/harness/tools/learn.py --root . --scope 'src/**' --rule 'Run the contract test' --what 'A contract regression escaped' --source BUG-001`. Use actual values. Apply with `--apply` only when saving is authorized. The preview preserves older tables. Applying an observation can extend the table while preserving older rows and their current status.

Only record a measured outcome when the supporting evidence is registered. Use `--outcome effective|ineffective` with `--result-evidence EVD-NNN`. Otherwise leave it pending. Never generalize a lesson outside this project automatically.

## 4. Promote
Consider a proposal when a lesson recurs and the evidence supports a concrete rule or check:
- `check`: propose the exact entry for `checks.json` and run `python .claude/harness/tools/check.py` once to show it works;
- `policy`: propose the exact line and the file it goes into;
- `guard`: propose a `guard.exempt` glob in `checks.json` or a permission rule in `.claude/settings.json`.

Show the change and apply it only after the user approves. Record what was promoted in the lesson's `Enforced by` column.

## Reading lessons
harness-start, harness-workflow and harness-plan read the rows whose scope matches the task: a `rule` is a requirement, a `hint` is advice, and a `superseded` row is history only. The SessionStart hook (`.claude/harness/tools/hooks.py session-start`) also injects up to 5 matching `rule` lessons. Mention the lesson IDs that applied in the session record.

Never delete a lesson. If a rule is wrong, add a new lesson that replaces it, set the old one to `superseded` and mark it `replaced by L-NNN` in its Rule column.
