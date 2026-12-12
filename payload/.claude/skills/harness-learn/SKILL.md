---
name: harness-learn
description: "Use when a mistake should not happen again: after a bug is fixed, a review finds a problem, checks fail three times, the user corrects the agent, or the user says learn from this, سجّل درس, اتعلم من ده. Records a lesson in docs/harness/LESSONS.md and, with approval, promotes it to an enforced rule or check."
---

# harness-learn

The harness improves itself from its own mistakes. A lesson is one mistake turned into one rule that the next task reads before it starts.

Read `docs/harness/POLICY.md`, `docs/harness/LESSONS.md` and the project's own instructions first. Run in the main session; only it can ask the user. Ask in the user's language. Use choices as described in harness-grill → "Show questions as choices".

## 1. Capture
Start from what happened in this session: the failed check, the bug, the review finding or the user's correction. Ask only for what is missing.
- **What went wrong:** one line, concrete, with a path or command.
- **Rule:** one line, an instruction for next time ("Run the migration test after editing `db/schema.sql`", not "be careful").
- **Scope** (single select): the paths or area it applies to (offer the areas in PROJECT-MAP.md), or `all`.
- **Enforced by** (single select, recommend the strongest that fits):
  - `check`: a command in `docs/harness/checks.json` can catch it;
  - `validator`: a document rule `tools/harness/validate.py` can catch;
  - `policy`: a written rule in POLICY.md or the project's AGENTS.md / CLAUDE.md;
  - `none`: a note only.
- **Source:** the BUG, task, review or session ID.
- **Status:** `rule` when it comes from a user correction, a fixed bug or a review finding; `hint` when it is only your own observation. **Seen:** `1`.

## 2. Duplicates
Search LESSONS.md for the same rule or scope. If one matches, add the new source to it and add 1 to its `Seen`, instead of a new row. A `hint` that reaches `Seen` 2 becomes a `rule`. If the user contradicts a lesson, set it to `superseded`; never delete it.

## 3. Record
Append a row to the table in `docs/harness/LESSONS.md` with the next `L-NNN` ID and today's date. Keep the table valid: one row per lesson, every column filled, `|` escaped.

If the table still has the older 7-column header (no `Status` and `Seen`), first propose upgrading it: add both columns and fill every existing row with `rule` and `1`, in one change the user approves. A table that mixes both forms fails `validate.py`.

## 4. Promote
Suggest promotion when a `rule` reaches `Seen` 2, or when its enforcement is `check` or `validator`:
- `check`: propose the exact entry for `checks.json` and run `python tools/harness/check.py` once to show it works;
- `policy`: propose the exact line and the file it goes into;
- `guard`: propose a `guard.exempt` glob in `checks.json` or a permission rule in `.claude/settings.json`.

Show the change and apply it only after the user approves. Record what was promoted in the lesson's `Enforced by` column.

## Reading lessons
harness-start, harness-workflow and harness-plan read the rows whose scope matches the task: a `rule` is a requirement, a `hint` is advice, and a `superseded` row is history only. The SessionStart hook (`tools/harness/hooks.py session-start`) also injects up to 5 matching `rule` lessons. Mention the lesson IDs that applied in the session record.

Never delete a lesson. If a rule is wrong, add a new lesson that replaces it, set the old one to `superseded` and mark it `replaced by L-NNN` in its Rule column.
