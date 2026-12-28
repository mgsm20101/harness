# Using the harness with any agent
The harness has three layers. An agent needs only the first; the second works whatever the agent does.

| Layer | Works with | What it gives |
|---|---|---|
| 1. Instructions | any agent that can read project files | `AGENTS.md` rules, skills, `python .claude/harness/tools/*.py` |
| 2. Git and CI | any agent and any person | project checks at commit (`templates/pre-commit`) and on the server (`templates/harness-ci.yml`) |
| 3. Hooks | Claude Code, Antigravity | fact gate, git-bypass block, session memory, checks before stopping |

Layer 1 is guidance that an agent can ignore. A local pre-commit hook can be skipped with `--no-verify`. CI cannot, when it is a required check.

## Which install option
| Agent | `--tool` | Notes |
|---|---|---|
| Claude Code | `claude` | all layers |
| Antigravity | `antigravity` | all layers; hooks in `.agents/hooks.json` |
| Codex | `codex` | layers 1 and 2 |
| Cursor, GitHub Copilot, OpenCode, Windsurf (Devin) | `any` | layers 1 and 2; they read `AGENTS.md` and `.agents/skills` |
| Cline | `claude` | reads `.claude/skills` and `AGENTS.md`, not `.agents/skills`; merge the fragment into `AGENTS.md` |
| Gemini CLI | `any` | add `AGENTS.md` to `context.fileName` in `.gemini/settings.json` |
| Anything else | `any` | if it does not load skills by itself, tell it: "read AGENTS.md, then .agents/skills/harness-start/SKILL.md" |

From the vendors' documentation, December 2026; not every tool was run with the harness. Two tools in one project: run the installer once per tool. An agent that reads both skill folders may then list each skill twice; use either one.

## When a skill names a tool your agent does not have
Skills name some Claude Code tools. Use the equivalent, or the fallback, and never skip the step.

| Need | Claude Code | Antigravity | Any other agent |
|---|---|---|---|
| Ask the user to choose | `AskUserQuestion` | `ask_question` | its own question UI, or numbered options with the recommended one marked; wait for the reply |
| Plan without writing | `EnterPlanMode`, `ExitPlanMode` | Planning mode and the implementation plan | its plan or read-only mode; otherwise write nothing until the user says "approved" / "موافق" |
| Delegate a stage | subagents in `.claude/agents/` | `invoke_subagent`, `.agents/agents/` | run the stage in the main session, one at a time, labelled `mode: inline`; a review of your own work is a self-review |
| Start a skill | `/harness-...` | `/harness-...` | its skill command, or read `<skills folder>/<name>/SKILL.md` and follow it |
| Shorten the context | `/compact` | `/compact` | its own command, or harness-handover and a new session |
| Resume | SessionStart hook | SessionStart hook | read the latest session record in `registry.json` first |
| Check before finishing | Stop hook | Stop hook | run `python .claude/harness/tools/check.py` yourself |

## Adding hooks for a new agent
Do not guess its format. If the agent can run a command on an event:
1. Register `python .claude/harness/tools/hooks.py probe` on its events, then edit a file, run a command and finish a turn.
2. Read `.claude/harness/.state/probe.jsonl`: one line per event with the field names and types. Values are not saved, except the event and tool names.
3. Remove the probe, and add an adapter in `hooks.py` from the recorded format and the vendor's documentation of the reply format.

For a read-only session use native plan mode when the hook receives `permission_mode=plan`, or launch with `HARNESS_READ_ONLY=1` for tools without that signal. Unset it before implementation. This skips Stop checks (no success recorded), tracing and checkpoints, blocks hooked edits and acknowledgments, and preserves session context and Git bypass checks. Shell commands are not sandboxed. A text-only request cannot reliably signal hook mode. Without that signal configured Stop commands can still run.

For diagnostics only, start a session with `HARNESS_TRACE=1` and run `python .claude/harness/tools/validate.py --audit`. Missing timestamps do not prove a hook never ran.
