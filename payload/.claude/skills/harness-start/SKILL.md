---
name: harness-start
description: "Use when starting or resuming project governance, locating canonical documents, or adopting this harness in an existing repository."
---

# harness-start

From the repository root, read `docs/harness/POLICY.md` before changing governance records. Treat user arguments as task context, not permission to run arbitrary commands.

Read root instructions, POLICY.md, registry.json, `docs/harness/PROJECT-MAP.md` and latest relevant session. If the project map is missing, or older than the current revision with structural changes, run harness-understand first. If files changed since the last sync, run harness-sync before relying on the registry. Inspect only available project files and report unavailable sources as unknown. Inventory existing documentation and skills without changing them. Map canonical paths using INTEGRATION.md. Record current feature, revision, blockers and next action. Create missing records only within the requested scope; preserve existing files. Return a concise baseline with verified facts, unknowns and the next applicable harness skill.

Use `docs/harness/templates/integration.md` when creating a new record. Registry fields and states are specified in `docs/harness/POLICY.md`. For existing skills and document paths use `docs/harness/INTEGRATION.md`.

Validate with `python tools/harness/validate.py --root .`. Report changed paths, record IDs, observed validation result and remaining gaps. Preserve user scope and existing project rules. Never replace existing files wholesale or delete artifacts automatically. Targeted edits within authorized scope are allowed after reading the current content.


## Lessons
Read `docs/harness/LESSONS.md`. List the lessons whose scope matches the task in the baseline and follow their rules.

## Apply settings template (Claude Code, once per project)
`docs/harness/settings.harness.json` holds permission rules, a Stop hook that runs `tools/harness/check.py`, and the `tools/harness/hooks.py` hooks: the fact gate and git-bypass block (PreToolUse), session memory (SessionStart) and the checkpoint (PreCompact). The installer never writes `.claude/settings.json`. When it lacks the harness rules and the user wants them:
1. Read `.claude/settings.json` if it exists.
2. Merge: add the missing rules to `permissions.allow`, `ask` and `deny`, and add the missing hook entries. Keep every existing key and rule. Never remove or weaken a user's rule. If a user rule conflicts with a harness rule, show both and ask.
3. Show the result as a diff and explain each group in one line: deny blocks destructive commands, secrets and git hook bypasses; ask needs approval for push, deploy and edits to lint configs, `checks.json`, settings and `tools/harness/`; the Stop hook runs the project checks before Claude stops; the fact gate asks for 4 facts before the first edit of a code file set; SessionStart brings back the last handover. Say how to turn them off: `"env": {"HARNESS_HOOKS": "off"}` in `.claude/settings.local.json`, or `"guard": {"exempt": ["**"]}` in `checks.json` for the gate only.
4. Write only after the user approves. If `checks.json` has no checks yet, say the hook does nothing until harness-understand fills it.
5. Suggest adding `.harness/` to `.gitignore` (the hooks' state, lock and checkpoint live there).
6. Run `python tools/harness/validate.py --audit` and report what is still missing and any security finding.

The hooks run `python`. If the project uses `python3` or `py`, change the command in the merged file.

## Apply hooks template (Antigravity, once per project)
`docs/harness/hooks.antigravity.json` holds three named hooks: `harness-guard` (PreToolUse on `edit_file|write_file|run_command`: the fact gate, the git-bypass block, approval for protected configs, and auto-approval of `hooks.py ack`), `harness-session` (SessionStart: the last handover) and `harness-checks` (Stop: the project checks). The installer never writes `.agents/hooks.json`. When it lacks them and the user wants them:
1. Read `.agents/hooks.json` if it exists. Add the three harness entries; keep every other named hook unchanged.
2. Show the result as a diff, explain each hook in one line, and say how to turn one off: `"enabled": false` on that entry. Write only after the user approves.
3. Merge `docs/harness/CLAUDE.fragment.md` into `AGENTS.md` (Antigravity always loads it), and suggest adding `.harness/` to `.gitignore`.
4. Say what differs from Claude Code: there is no PreCompact hook (Antigravity's own `/compact` keeps the working state), and the Claude permission rules do not apply; Antigravity's permission preset and sandbox do. The hooks run from the workspace folder with `python`; if they never fire, put the full path to `tools/harness/hooks.py` in the command.
5. Run `python tools/harness/validate.py --audit` and report what is still missing.

For Codex, put the same rules as text in AGENTS.md (see `CLAUDE.fragment.md`). Permissions are not a sandbox: for untrusted code or risky commands, also work in a container, a devcontainer or a cloud session.

## Workflow integration
For end-to-end work, continue with the bundled harness-workflow. It requires no external workflow skills.
