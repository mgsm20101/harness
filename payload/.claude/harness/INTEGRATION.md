# Adopt alongside existing project files

This harness is standalone. Do not install or invoke Spec Kit or Superpowers to use it. It does not audit the project's existing skills.

1. Read root and applicable nested project instructions and inspect actual documents.
2. Keep existing canonical specifications, plans, tasks, ADRs and evidence at their current paths. Register their IDs/links instead of copying them into another framework.
3. Use bundled harness-plan, harness-implement and harness-review for workflow execution. Optional existing domain skills may complement reviews when actually available; record what was used and do not claim unobserved checks.
4. Resolve scope/rule conflicts explicitly and preserve project-specific policies. The harness does not modify third-party skills or plugin settings.
5. The rules are in CLAUDE.fragment.md. `--enable rules` puts them in `.claude/rules/harness.md` (Claude Code) or in a marked block of `AGENTS.md` (every other agent) without touching your own text. Run the read-only validator, then check that your agent finds the harness skills (AGENTS-COMPAT.md lists where each agent looks).

Upgrading: preview with `--update`, then apply. Files you changed are kept and their new version is staged for you to merge. A 1.x project is also moved to the 2.x layout: records go to `docs/.records/`, features to `docs/features/`, and the harness to this folder. The preview lists every move and every changed line; `--rollback` undoes it.

Optional CI: use `templates/harness-ci.yml`, or add `python .claude/harness/tools/validate.py --root .` (documents) and `python .claude/harness/tools/check.py --root .` (the project's checks) to an existing job. The installer sets up no hooks or required checks; harness-start offers them and applies each one only after approval.
