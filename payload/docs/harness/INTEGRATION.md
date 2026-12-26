# Adopt alongside existing project files

This harness is standalone. Do not install or invoke Spec Kit or Superpowers to use it. It does not audit the project's existing skills.

1. Read root and applicable nested project instructions and inspect actual documents.
2. Keep existing canonical specifications, plans, tasks, ADRs and evidence at their current paths. Register their IDs/links instead of copying them into another framework.
3. Use bundled harness-plan, harness-implement and harness-review for workflow execution. Optional existing domain skills may complement reviews when actually available; record what was used and do not claim unobserved checks.
4. Resolve scope/rule conflicts explicitly and preserve project-specific policies. The harness does not modify third-party skills or plugin settings.
5. Merge CLAUDE.fragment.md selectively into existing instructions: `CLAUDE.md` for Claude Code, `AGENTS.md` for every other agent. Run the read-only validator, then check that your agent finds the harness skills (AGENTS-COMPAT.md lists where each agent looks).

Upgrading from a previous package: preview the installer, inspect conflicts and manually merge the requested revisions. Targeted edits are permitted, automatic replacement is not. Keep prior artifacts and history. No provider configuration or migration is needed.

Optional CI: use `templates/harness-ci.yml`, or add `python tools/harness/validate.py --root .` (documents) and `python tools/harness/check.py --root .` (the project's checks) to an existing job. The installer sets up no hooks or required checks; harness-start offers them and applies each one only after approval.
