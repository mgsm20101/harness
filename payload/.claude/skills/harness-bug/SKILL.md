---
name: harness-bug
description: "Use when something is broken, wrong, slow or stopped working, or the user wants to log a bug, error, crash or regression, even if they only say fix it (عندي بج, سجّل بج, في مشكلة, مش شغال, بيطلع error, بطيء, كان شغال ووقف): captures a complete report with clickable questions, checks for duplicates, registers it as BUG-NNN, then fixes it now through the bug workflow or keeps it in the open-bugs list."
---

# harness-bug

For planning or inspection only, use **draft-only** mode. This overrides every later write instruction, including nested skills. Check duplicates and draft the report without allocating a BUG ID, registering or fixing it.

Read `.claude/harness/POLICY.md`, `docs/.records/PROJECT-MAP.md` (if present) and the project's own instructions first. Run in the main session; only it can ask the user. Ask in the user's language. Use choices for known answers as described in harness-grill → "Show questions as choices" (`AskUserQuestion` in Claude Code, numbered options elsewhere).

## 1. Capture
Start from what the user already said. Ask only for what is missing, one question at a time.

Look before you ask. Search the code, logs and tests for the error text or the feature named, and report what you found with paths.

As text:
- **Title:** one line.
- **Steps to reproduce:** numbered.
- **Expected vs actual.**
- **Error message, log, screenshot or failing input:** a path or the pasted text. Remove secrets, tokens and personal data before saving.

As choices:
- **Severity** (single select). Recommend one from the impact described:
  - `critical`: data loss, security hole, or main flow down for everyone;
  - `high`: main flow broken for some users, with no workaround;
  - `medium`: broken, but a workaround exists;
  - `low`: cosmetic or minor.
- **Frequency** (single): always, sometimes, once so far.
- **Environment** (multi select): the platforms, browsers, devices or environments the project map lists, plus the version or revision.
- **Regression?** (single): worked before, never worked, unknown. If it worked before, ask since when or which version.
- **Workaround?** (single): yes (then ask what it is), no.

## 2. Duplicates
Search the registry and `docs/bugs/` for records with the same error, area or symptoms. If one is likely the same, show it and ask (single select):
- same bug: add the new details to it;
- different bug;
- not sure: register it linked to the other one.

## 3. Register
1. Write `docs/bugs/BUG-NNN.md` from `.claude/harness/templates/bug.md`. If `docs/.records/registry.json` does not exist yet, copy it from `.claude/harness/templates/registry.json`.
2. Register it in the registry: `kind: bug`, `status: open`, `severity`, `owner`, `updated`, and `links` to the affected feature or requirement if known.
3. Tell the user the ID.

## 4. Decide (single select)
- **Fix now** (recommended for critical and high).
- **Later:** status `triaged`; harness-status lists it.
- **Won't fix:** status `wontfix`, with the reason and who decided.
- **Duplicate:** status `duplicate`, with `duplicate_of: BUG-NNN`.

## 5. Fix now

Before closure follow the strict verification contract in POLICY.md, including typed regression evidence or an approved manual exception, matching snapshot and explicit acceptance.
1. Set the status to `fixing`.
2. Run the bug path of harness-workflow with class `small` (escalate to `major` if the fix changes behaviour others rely on): reproduce → root cause → fix plan in plan mode for approval → failing regression test → minimal fix → review → verify.
3. Record the regression test run as evidence linked to the bug.
4. Set `fixed` with the exact `revision`. Set `closed` only when passing evidence at that same revision links the bug and the user accepts.
5. The next harness-release lists it under Fixed in the CHANGELOG.
6. Suggest `/harness-learn` with the bug as its source, so the root cause becomes a rule or a check.

A bug that cannot be reproduced stays `open` with what was tried. Ask the user for more detail instead of guessing a fix.

Preserve unrelated content. No automatic deletion, commits, publishing or deployment.
