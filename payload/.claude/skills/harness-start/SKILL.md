---
name: harness-start
description: "Use when setting up the harness in a project, or starting or resuming project governance and locating its documents (جهّز المشروع, نبدأ منين)."
---

# harness-start

For planning or inspection only, use **draft-only** mode. This overrides every later write instruction, including nested skills. Report missing setup, map and sync work without installing or merging anything.

From the repository root, read `.claude/harness/POLICY.md` before changing governance records. Treat user arguments as task context, not permission to run arbitrary commands.

Read root instructions, POLICY.md, registry.json, `docs/.records/PROJECT-MAP.md` and latest relevant session. If the project map is missing, or older than the current revision with structural changes, run harness-understand first. If files changed since the last sync, run harness-sync before relying on the registry. Inspect only available project files and report unavailable sources as unknown. Inventory existing documentation and skills without changing them. Map canonical paths using INTEGRATION.md. Record current feature, revision, blockers and next action. Create missing records only within the requested scope; preserve existing files. Return a concise baseline with verified facts, unknowns and the next applicable harness skill.

Use `.claude/harness/templates/integration.md` when creating a new record. Registry fields and states are specified in `.claude/harness/POLICY.md`. For existing skills and document paths use `.claude/harness/INTEGRATION.md`.

Validate with `python .claude/harness/tools/validate.py --root .`. Report changed paths, record IDs, observed validation result and remaining gaps. Preserve user scope and existing project rules. Never replace existing files wholesale or delete artifacts automatically. Targeted edits within authorized scope are allowed after reading the current content.


## Lessons
Read `docs/.records/LESSONS.md` if it exists. List the lessons whose scope matches the task in the baseline and follow their rules.

## Apply settings template (Claude Code, once per project)
`.claude/harness/settings.harness.json` holds permission rules, a Stop hook that runs `.claude/harness/tools/check.py`, and the `.claude/harness/tools/hooks.py` hooks: the fact gate, the git-bypass block and the check for destructive commands (PreToolUse), session memory (SessionStart) and the checkpoint (PreCompact). The installer adds them when it is run with `--enable hooks`; suggest that first, because it shows the change, keeps the user's settings and can be undone. Without the installer, when `.claude/settings.json` lacks the harness rules and the user wants them:
1. Read `.claude/settings.json` if it exists.
2. Merge: add the missing rules to `permissions.allow`, `ask` and `deny`, and add the missing hook entries. Keep every existing key and rule. Never remove or weaken a user's rule. If a user rule conflicts with a harness rule, show both and ask.
3. Show the result as a diff and explain each group in one line: deny blocks force pushes, secrets and git hook bypasses; ask needs approval for push, deploy, deleting folders and edits to lint configs, `checks.json`, settings and `.claude/harness/tools/`; the Stop hook runs the project checks before Claude stops; the fact gate asks for 4 facts before the first edit of a code file set; SessionStart brings back the last handover. Say how to turn them off: `"env": {"HARNESS_HOOKS": "off"}` in `.claude/settings.local.json`, or `"guard": {"exempt": ["**"]}` in `checks.json` for the gate only.
4. Write only after the user approves. If `checks.json` has no checks yet, say the hook does nothing until harness-understand fills it.
5. The hooks keep their state in `.claude/harness/.state/`; the harness ignores that folder in git itself. If the project ignores the whole agent folder, tell the user: the git and CI checks below need `.claude/harness/` in the repository.
6. Run `python .claude/harness/tools/validate.py --audit` and report what is still missing and any security finding.

The hooks run `python`. If the project uses `python3` or `py`, change the command in the merged file.

## Apply hooks template (Antigravity, once per project)
`.claude/harness/hooks.antigravity.json` holds three named hooks: `harness-guard` (PreToolUse on `edit_file|write_file|run_command`: the fact gate, the git-bypass block, the check for destructive commands, approval for protected configs, and auto-approval of `hooks.py ack`), `harness-session` (SessionStart: the last handover) and `harness-checks` (Stop: the project checks). The installer adds them, with absolute paths for this computer, when it is run with `--enable hooks`; suggest that first. Without the installer, when `.agents/hooks.json` lacks them and the user wants them:
1. Read `.agents/hooks.json` if it exists. Add the three harness entries; keep every other named hook unchanged.
2. Show the result as a diff, explain each hook in one line, and say how to turn one off: `"enabled": false` on that entry. Write only after the user approves.
3. If `AGENTS.md` lacks the harness rules, add `.claude/harness/CLAUDE.fragment.md` between the lines `<!-- harness:start -->` and `<!-- harness:end -->` (Antigravity always loads `AGENTS.md`).
4. Say what differs from Claude Code: there is no PreCompact hook (Antigravity's own `/compact` keeps the working state), and the Claude permission rules do not apply; Antigravity's permission preset and sandbox do. Use absolute paths to Python and to the installed hooks.py and check.py in the proposed machine-local merge. Antigravity CLI may start the hook process outside the workspace. Quote paths containing spaces. Verify launch and injected context before reporting hooks as active.
5. Run `python .claude/harness/tools/validate.py --audit` and report what is still missing.

## Any other agent
If `AGENTS.md` lacks the harness rules, suggest running the installer with `--enable rules`, or add `.claude/harness/CLAUDE.fragment.md` between the lines `<!-- harness:start -->` and `<!-- harness:end -->` after approval. `.claude/harness/AGENTS-COMPAT.md` lists what to use when a skill names a tool this agent does not have. There are no harness hooks here, so recommend the git and CI checks below.

## Git and CI checks (any agent, once per project)
They run the project checks whoever wrote the code. Offer them when `checks.json` has checks. Install each one only after the user approves it:
1. **pre-commit:** find the path with `git rev-parse --git-path hooks/pre-commit`. If no hook exists there, copy `.claude/harness/templates/pre-commit` to it and make it executable. If the project already has a hook, husky or the pre-commit tool, do not replace it: show the line to add, `python .claude/harness/tools/check.py --root . --on stop`. If the harness is in a subfolder of the repository, set `project=` in the copy. Say that every commit now waits for the `stop` checks, and that each clone needs its own copy.
2. **CI:** for GitHub, copy `.claude/harness/templates/harness-ci.yml` to `.github/workflows/harness.yml` and add the project's setup steps and default branch. For another CI, add the same two commands to its config. Tell the user to make it a required check; you cannot do that for them.
3. Run `python .claude/harness/tools/check.py` once and report the result before the user relies on either.

Permissions are not a sandbox: for untrusted code or risky commands, also work in a container, a devcontainer or a cloud session.

## Workflow integration
For end-to-end work, continue with the bundled harness-workflow. It requires no external workflow skills.
