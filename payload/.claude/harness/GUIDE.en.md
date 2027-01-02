# Harness user guide (English)
Version 2.4 • النسخة العربية: [GUIDE.ar.md](GUIDE.ar.md)

## 1. What it is
The harness adds a disciplined way of working to any project you open with an AI coding agent: Claude Code, Antigravity, Codex, Cursor and others ([AGENTS-COMPAT.md](AGENTS-COMPAT.md) shows what each one gets). This guide says "Claude" for short; read it as your agent. The harness gives it a map of the project, plans that are critiqued and revised before coding, tests and review before anything is called done, and records that let any later session pick up where the last one stopped.

It is not an application framework. It does not build, test or deploy your app: it makes Claude use your project's own tools, and record what actually happened.

## 2. Requirements
- An AI coding agent, opened at the project root. Hooks work in Claude Code and Antigravity only.
- Python 3.10 or newer (`py -3` on Windows) for the installer, `validate.py` and `scan.py`.
- Git, optional but recommended: it is needed to install from a repository and to detect changed, renamed or stale files.

## 3. Install
**Fast (recommended).** From the harness package folder:

```powershell
.\install.ps1 -Target D:\work\my-app
```
```powershell
.\install.ps1 -Target D:\work\my-app -Apply
```

The first command only previews. The second creates the files and runs the validator. To install straight from a repository:

```powershell
.\install.ps1 -Target D:\work\my-app -Source https://github.com/mgsm20101/harness.git -Ref v2.4.0 -Apply
```

On Linux/macOS use `./install.sh --target ~/work/my-app [--source URL] [--ref TAG] --apply`.

**Manual.** `python tools/install.py --target <project>` to preview, then add `--apply`.

The installer never overwrites. If any file it would write already exists with different content, it installs nothing and names the file.

**With npx (easiest).** In your project folder run `npx github:mgsm20101/harness#v2.4.0`. It asks:
1. Which tool: Claude Code, Codex, Antigravity or any other agent.
2. Where: this project (the full harness), or the tool for every project (the portable skills only).
3. What to turn on now: automatic skills and guards (recommended), automatic skills only, or nothing.

It shows what it will write and installs only after you answer `y`. To skip the questions, add `--tool claude|codex|antigravity|any --scope project|user --yes`. Node 18+, Python 3.10+ and git are required.

**Which tool, and where.**
- `-Tool claude` (default): skills go in `.claude/skills/`, agents in `.claude/agents/`.
- `-Tool codex`: skills go in `.agents/skills/`. The Claude subagents are skipped, so Codex runs every stage itself (`mode: inline`). Its rules go into `AGENTS.md`.
- `-Tool antigravity` and `-Tool any`: see "Antigravity" and "Any other agent" in section 9.
- `-Scope project` (default): the full harness, in the folder given by `-Target`.
- `-Scope user`: only the skills that work without the project files (today `harness-grill`). They go into `~/.claude/skills` (Claude), `~/.agents/skills` (Codex and `any`) or `~/.gemini/config/skills` (Antigravity) and are available in every project. The rest of the harness needs the project files, so the installer lists it as not installed.

```powershell
.\install.ps1 -Target D:\work\my-app -Tool codex -Apply
.\install.ps1 -Scope user -Apply
.\install.ps1 -Scope user -Tool codex -Apply
```

**After installing:**
1. If you did not turn on the rules and guards during the install, run it again with `--update --enable rules,hooks --apply` (`-Update -Enable rules,hooks -Apply` in PowerShell). What it writes:
   - Rules: `.claude/rules/harness.md` for Claude Code, or a marked block in `AGENTS.md` for other agents. `CLAUDE.md` is never touched.
   - Hooks: added to `.claude/settings.json` or `.agents/hooks.json`.

   The preview lists these files, your own content in them stays, and `--rollback` undoes it.
2. Restart your agent in the project so it discovers the skills and agents.
3. Type `/harness` and check that the `harness-*` commands appear.

## 4. Your first session
1. `/harness-understand`: Claude reads the code and writes `docs/.records/PROJECT-MAP.md` (stack, folders, entry points, commands, conventions, unknowns). Review the Unknowns section and answer what you can.
2. `/harness-start`: Claude records the governance baseline: existing specs, plans and ADRs are registered where they already are, not copied.
3. Start real work: say what you want in your own words (next section).

## 5. Everyday flows
**Just say it.** You do not need to know the skill names. With the rules turned on, the agent decides from your words, in any language:

| You say | What happens |
|---|---|
| "Add PDF export" | questions, plan, your approval, then the work |
| "I need a complete stock system" | split into stages in `docs/ROADMAP.md`; only the first one is planned in detail |
| "Later we should add notifications" | noted in `docs/ROADMAP.md`, nothing is built |
| "The button does not work" | reproduce, find the cause, fix, test |
| "Change this text" | done directly, then checked |
| "Where are we?" | a status report |
| "Why does the code do this?" | an answer, no files |

It tells you in one line how it understood you. If your words have two meanings that lead to different work, it asks one question. If it understood wrong, say so and it switches. You can still name a skill yourself, as in the examples below.

**New feature.**
`/harness-workflow Add CSV export to the orders page`
Claude first interviews you (see "Grill me" below), then plans, runs the SWOT refinement loop, and shows you the final plan. After you approve, it implements with tests, gets a review, records evidence and asks you to accept closure.

**Planning happens in plan mode, and you see the plan first.**
When you ask for a plan ("plan this", `/harness-plan`), Claude switches to plan mode, where it can read but not change anything. There it:
1. asks its questions;
2. runs the SWOT rounds;
3. shows you the whole plan in one fixed layout: summary, scope, decisions, requirements, steps with files, risks, SWOT, open items, and the files it will write.

You approve it, or ask for changes and get a revised plan. Only after approval does it write the spec, plan and tasks. In Codex or another tool, Claude asks you to switch to its read-only mode if it has one. Otherwise it shows the same plan and waits for your explicit "approved".

**Questions you click, not type.**
A question with known answers appears as clickable choices. The recommended answer comes first. "Other" is always there for your own answer. Questions where several answers fit (roles, platforms) let you tick more than one. Open questions (why, numbers, names) stay as text. In tools without a choice box, you get numbered options and can reply with one or more numbers.

**Grill me: full understanding before any plan.**
`/harness-grill I want to add a loyalty points system`
Claude asks one question at a time, each with its recommended answer, so you can reply "ok". It asks the why behind every requirement until it reaches the real business reason. It turns vague words like "fast" or "all users" into numbers and rules, and checks the code before asking anything the code can answer. It covers purpose, users, scope, data, flows, edge cases, integrations, security, rollout and acceptance. Say "you decide" to accept its recommendation as an assumption, or "enough" to stop. It ends with a summary for you to confirm, saved in `grill.md`. Planning starts after that. `/harness-workflow`, `/harness-plan` and `/harness-refine` run this step automatically.

**Plan only, refined until final.**
`/harness-refine Plan moving authentication to OAuth`
One agent plans, and a separate critic agent reviews the plan with SWOT and writes a revision brief: the exact changes that close each serious weakness. The planner applies it and the critic checks again. You no longer copy the plan between two chat tools by hand.
- The loop stops when no critical or high issue is left, after at most 5 rounds, or when a round changes nothing. You see one line per round.
- At the end Claude always explains the weaknesses still open, grouped by type (security, data, performance, testing, scope and so on): what each one is, what can happen if it stays, and what fixing it costs.
- You pick which types you accept. For the rest you choose 1 to 3 extra rounds aimed only at them, or move them out of scope. A critical issue is asked about on its own and never accepted with a group.
- For a `major` change a second critic (B) reviews the plan once after the first one is satisfied. Its critical or high issues come back marked `B-` and share the same 5-round limit. The review stage of a `major` change works the same way.
- In every class, a round that raises the same problems (same places, same types) as the last one counts as stalled, and the loop stops.
No code is written.

**Report or log a bug.**
`/harness-bug the orders total is wrong when a coupon is applied`

Claude first searches the code and logs for the error. It then asks only what is missing:
- as text: steps, expected vs actual, and the error;
- as clickable choices: severity, how often it happens, which environments (several allowed), whether it worked before, and whether there is a workaround.

It checks for a duplicate and saves the report as `BUG-NNN` in `docs/bugs/`. Then you choose:
- **Fix now:** it goes through the bug flow below and is released as a PATCH.
- **Later:** it is marked `triaged`, and `/harness-status` lists open bugs by severity.
- **Won't fix**, or **duplicate**.

A bug is closed only when a passing regression test at the fix revision is recorded.

**Fix a bug.**
`/harness-workflow Orders total is wrong when a coupon is applied`
Claude reproduces the bug, finds the root cause, writes a failing test, then the smallest fix, then review and verification.

**Files changed outside the harness.**
`/harness-sync`
After pulls, manual edits or reorganizing. Claude fixes records for moved files, registers new documents, and lists features whose code changed after they were verified.

**Move or remove a file.**
`/harness-sync Move the old API notes to docs/api and remove the duplicate`
Claude shows a move plan and waits for your yes. Then it moves the file with `git mv`, fixes every link, checks everything, and only then removes. Removal means moving to `docs/.records/archive/<date>/`; permanent deletion needs a second, explicit request from you.

**How big is the change? (change class)**
At the start Claude classifies every request and tells you why. The class decides how much process runs and which part of the version changes:

| Class | Example | Questions | SWOT rounds | Version |
|---|---|---|---|---|
| `major` | renaming an API, removing a setting, changing a data format | full | up to 5 + ADR | 1.4.2 → 2.0.0 |
| `feature` | new export page, new report | full | up to 5 | 1.4.2 → 1.5.0 |
| `small` | bug fix, small function, refactor | focused | 1 | 1.4.2 → 1.4.3 |
| `chore` | docs, tests, tooling only | minimal | 0 | no change |

You can disagree ("this is small"). Claude takes the larger class when unsure, and re-checks the class against the real diff before release.

**Release a version.**
`/harness-release`
Claude collects the closed work since the last release and takes the largest class. It shows you old → new version with reasons, updates every version file (`package.json`, `*.csproj`, `pyproject.toml`, `VERSION`…) and `CHANGELOG.md`, and runs the full tests. It then asks you separately before commit, tag, push and deploy. A release never includes unverified work. A bad release is withdrawn and fixed by a new version, never rewritten. Check the numbers yourself with `python .claude/harness/tools/version.py --root . --class feature`.

**Status.**
`/harness-status`: what is verified, what is only reported, blockers and next actions.

**End of day / switching sessions.**
`/harness-handover`: writes a session record so the next session, or a colleague, can resume from files alone. Next time, `/harness-workflow resume` continues from the first unfinished stage.

## 6. All commands
| Command | Use it when |
|---|---|
| `/harness-understand` | first contact with a codebase, or the project map is old |
| `/harness-start` | adopting the harness or starting a session |
| `/harness-sync` | files changed, were added, moved, or need relocation/removal |
| `/harness-workflow` | running a whole feature or bug from request to closure |
| `/harness-grill` | being questioned until every decision and its reason is clear, before planning |
| `/harness-plan` | writing a spec, plan and tasks (starts with grill) |
| `/harness-refine` | iterating a plan with SWOT until it is final |
| `/harness-feature` | registering a feature with its requirements and tasks |
| `/harness-implement` | building an approved task, or diagnosing and fixing a bug |
| `/harness-review` | reviewing changes against requirements and code quality |
| `/harness-security` | a security audit of dependencies, secrets, settings and code, with evidence for each finding |
| `/harness-ui` | designing or improving a page with ten fixed rules, with desktop and phone screenshots |
| `/harness-evidence` | recording a real test or check result |
| `/harness-close` | deciding whether a feature can be closed, or reopening it |
| `/harness-adr` | recording an architecture or process decision |
| `/harness-status` | a progress and blockers report |
| `/harness-lifecycle` | archiving or superseding old records |
| `/harness-release` | shipping closed work as a new version (MAJOR/MINOR/PATCH by change class) |
| `/harness-bug` | reporting or logging a bug (BUG-NNN), then fixing now or later |
| `/harness-learn` | turning a mistake into a lesson (L-NNN) that every later task follows |
| `/harness-handover` | ending a session or handing work over |

## 7. How Claude delegates (agents)
The main Claude session is always the coordinator. It hands single stages to helper agents in `.claude/agents/`: explorer, planner, critic, implementer, reviewer. Helpers cannot start other helpers.

Every helper must save its result to `docs/.records/runs/<RUN-ID>/<stage>-<round>.md` and end its reply with a `HARNESS-RESULT` block (status, outputs, issues, next action). If the block is missing, the coordinator reads the file. If both are missing, the stage is marked blocked and rerun or done directly. A stage is never assumed to have succeeded.

If your agent has no subagents, the same steps run in the main session and are labelled `mode: inline`.

## 8. Where things live
| Path | Contents |
|---|---|
| **Your documents** | |
| `docs/STATUS.md` | dated progress summary |
| `docs/ROADMAP.md` | later stages and future tasks |
| `docs/features/<FEAT-ID>-<name>/` | `spec.md`, `plan.md` and `tasks.md` of one feature |
| `docs/bugs/` | bug reports |
| **Internal records** | |
| `docs/.records/PROJECT-MAP.md` | project map from `/harness-understand` |
| `docs/.records/registry.json` | the index: every record's ID, kind, status, path, links |
| `docs/.records/runs/<RUN-ID>/` | workflow run, plan/critique rounds, agent results, sync records |
| `docs/.records/evals/` | recorded eval runs |
| `docs/.records/archive/<date>/` | files removed through `/harness-sync` |
| **The harness** (`.agents/harness/` for agents other than Claude Code) | |
| `.claude/harness/templates/` | blank templates Claude copies from |
| `.claude/harness/POLICY.md`, `WORKFLOW.md` | the rules Claude follows |
| `.claude/skills/harness-*/`, `.claude/agents/harness-*.md` | the commands and helper agents |
| `.claude/harness/tools/validate.py`, `scan.py`, `check.py`, `evals.py` | checking tools |
| `docs/.records/LESSONS.md` | lessons learned (`/harness-learn`); never overwritten by an update |
| `.claude/harness/checks.json` | your project's checks for `check.py`; never overwritten by an update |
| `.claude/harness/settings.harness.json` | permission rules and hooks to merge into `.claude/settings.json` |
| `.claude/harness/.state/` | hook state, update backups; git ignores it by itself |

Nothing appears in `docs/` until it has real content, so a new install adds only the agent folder. A project with two agents has one harness folder; both use it.

IDs look like `FEAT-001`, `REQ-001`, `TASK-001`, `ADR-001`, `EVD-001`, `CLOSE-001`, `SES-001`, `DOC-001`. They are never reused.

## 9. Checking tools
```powershell
python .claude/harness/tools/validate.py --root .
```
Checks the registry: IDs, states, safe paths, links, unfilled template text, and that closed features have passing evidence at the same revision. Exit code 1 on errors. It reads only; it never runs your tests.

```powershell
python .claude/harness/tools/scan.py --root . --since <last-sync-commit>
```
Read-only drift report: MISSING (registered file not found, with likely new location), UNREGISTERED (documents with no record), CHANGED (git changes since the commit), STALE (closed/verifying features whose code changed). Add `--json` for machine output.

Both can be added to CI next to your real tests; they never replace them.

```powershell
python .claude/harness/tools/check.py
```
Runs **your project's own checks** (tests, lint, type check, build) listed in `.claude/harness/checks.json`. `/harness-understand` proposes the list from the commands it finds and writes it after you approve. Each command runs without a shell and with a timeout. Exit code 2 means a check failed. Add `--json` for machine output.

```powershell
python .claude/harness/tools/evals.py
```
Shows the pass rate of recorded eval runs (`docs/.records/evals/`) per harness version and per scenario. See "How to record a run" in `WORKFLOW-EVALS.md`.

```powershell
python .claude/harness/tools/validate.py --audit
```
A read-only audit of your setup, across the project, local and user settings:
- **Presence:** the harness hooks, stop checks in `checks.json`, the deny rule for `--no-verify`, the ask rule for `.claude/harness/tools/**`, and a session record.
- **Security:** `defaultMode` set to `bypassPermissions` or `dontAsk`, `Bash(*)` allowed, `HARNESS_HOOKS=off` committed in the shared `.claude/settings.json`, and secret-like strings in `CLAUDE.md`, `AGENTS.md` or the settings. A secret is reported as file:line and the pattern name only; its value is never printed.
- **Information:** other hooks that are not the harness's.
- The top 3 actions.

`--json` gives the same data for tools, and `--home DIR` sets where the user settings are read. Exit code 1 only for a security finding. `/harness-status` and `/harness-start` run it.

### Automatic checks and safety rules (Claude Code)
`.claude/harness/settings.harness.json` holds the permission rules and the hooks. `--enable hooks` or `/harness-start` merges them into `.claude/settings.json` after you approve. Your own settings are kept.
- **A Stop hook.** Before Claude finishes, it runs `check.py`. If a check fails, Claude gets the error and fixes it first. After 3 failed attempts in one turn, it stops and tells you, instead of looping.
- **Permission rules:**
  - blocked: force push, and reading `.env`, `secrets/` and key files;
  - asks you first: `git push`, publishing and deploying;
  - allowed without asking: the harness tools.

Rules are not a sandbox. For risky work, use a container, a devcontainer or a cloud session. Codex gets the same rules as text in AGENTS.md.

### Guards before edits (Claude Code)
`.claude/harness/tools/hooks.py` runs as hooks from the same settings. Starting Python on each edit or shell call costs a little time.

**Fact gate.** The first edit of a code file in a session is blocked once. Claude must first reply with 4 short facts:
1. who imports or uses the file (for a new file: who will call it);
2. which public functions or classes change (for a new file: that no existing file already does this);
3. the data format, if any;
4. your instruction, quoted (a helper agent quotes its delegated brief).

Then it retries, and the edit goes through.
- One block covers a whole file set: the target plus the other code files already changed in git, up to 15. The retry to any file of that set clears all of them.
- Gated: code files (`.py`, `.ts`, `.cs`, `.sql`, `.sh` and similar). Never gated: Markdown, `docs/.records/**` and `.claude/harness/.state/**`. Helper agents are gated too.
- Exempt by default: tests, snapshots, `generated/`, `dist/` and `build/`. The list is `"guard": {"exempt": [...]}` in `.claude/harness/checks.json`. Migrations stay gated.
- For files Claude will touch that are not changed yet, it gives their facts too, then runs `python .claude/harness/tools/hooks.py ack <file> ...` once.
- To turn off only the gate: `"guard": {"exempt": ["**"]}`.

The gate checks that the facts were given, not that they are true. Read them.

**Destructive commands.** The command is read before it runs, in Bash, PowerShell, lean-ctx and Antigravity:

| Answer | Commands |
|---|---|
| Refused | deleting a drive, the home folder, the whole project, `.git` or a system folder; `git push --force`; `DROP DATABASE`; formatting a disk |
| Asks you, and shows what would be lost | deleting a folder or many files; `git reset --hard`, `git clean`, `git checkout .` and `git restore` when there are uncommitted changes; deleting an unmerged branch or a remote one; `DROP TABLE`, `TRUNCATE`, `DELETE` or `UPDATE` without `WHERE`; Docker volumes; `terraform destroy`; cloud and cluster deletes |
| Asks you | a change that removes more than half of a file longer than 50 lines (Claude Code and lean-ctx) |
| Not interrupted | deleting one file, `node_modules`, caches, build output that git ignores, and temporary folders |

If you really need a refused command, run it yourself. Limits: it reads the text of the command. A script that deletes from the inside, an alias, or a command built while running is not seen, and the check lets a command pass if it cannot read it. Git and backups stay your real protection. If your `.claude/settings.json` still has the older deny rules for `rm -rf` and `git reset --hard`, they refuse those commands before this question; remove them if you prefer to be asked.

**No skipping git hooks.** Commands that skip git hooks are blocked: `--no-verify` (or a shortening such as `--no-veri`), `-n` inside a `git commit` flag group such as `-am x -n`, and `-c core.hooksPath=...` or `--config-env core.hooksPath`. Claude fixes what the hook reports instead. This reads the command text, so it is best-effort; the deny rules are a second layer.

**Protected configs.** Claude asks you before it edits lint and format configs (`.eslintrc*`, `eslint.config.*`, `.prettierrc*`, `ruff.toml`, `.flake8`, `mypy.ini`), `.claude/harness/checks.json`, `.claude/settings*.json` and `.claude/harness/tools/**`. Limits: `bypassPermissions` mode skips ask rules, and a write through Bash or PowerShell skips both these rules and the fact gate.

**lean-ctx.** The hooks check the lean-ctx MCP tools that edit files or run commands (`ctx_patch`, `ctx_edit`, `ctx_refactor`, `ctx_shell`, `shell`, `ctx_execute`, `ctx_call`) like the native ones. The permission rules do not: `Bash(...)` and `Read(...)` rules never match an MCP tool, so limit those in lean-ctx itself. A rename with `ctx_refactor` can change files the call does not name. After upgrading from 1.13.0 or older, run `/harness-start` to merge the new `PreToolUse` entry; the audit reports it while it is missing.

**Turning the hooks off.** Two profiles: `standard` (the default, everything on) and `off`. For a false block or an emergency, add `"env": {"HARNESS_HOOKS": "off"}` to `.claude/settings.local.json`; every harness hook then does nothing, the git check included. Never put it in the shared `.claude/settings.json`: it would turn the guards off for the whole team, and the audit flags it.

### Session memory
- At startup, resume, `/clear` and after compaction, a SessionStart hook gives Claude a short summary (at most 2,000 characters): the latest session's next exact action, an open workflow run, failing checks, and the `rule` lessons whose scope matches your changed files. Claude still reads the handover itself.
- Before compaction a PreCompact hook writes `.claude/harness/.state/checkpoint.json` (branch, changed files, active run). The summary after compaction includes it.
- Session records have "What worked", "What did not work and why" and "Not tried yet", so the next session does not repeat a failed attempt.
- `/harness-workflow` suggests `/compact` at stage boundaries: after plan approval and before review.

### Lessons learned
When something goes wrong (a bug fixed, a check failing three times, you correcting Claude), run `/harness-learn`. It writes one concrete rule to `docs/.records/LESSONS.md` with the paths it applies to. Every later task, plan and review reads the matching rules first.

Each lesson has a **Status** and a **Seen** count:
- `rule` is binding. A lesson from your correction, a fixed bug or a review finding starts as a rule.
- `hint` is advice. A lesson from Claude's own observation starts as a hint. A hint seen twice becomes a rule.
- `superseded` is history. When you contradict a lesson it is marked superseded, never deleted.

A rule seen twice, or one a command can catch, is offered as a check in `checks.json` or a line in your policy, after your approval. Older 7-column tables still validate; `/harness-learn` upgrades them to the new columns after your approval. At the end of a session `/harness-handover` offers candidate lessons as choices, and only the ones you approve are written.

### Page design
Say "design the landing page" or "this page looks AI-made", or use `/harness-ui`.
1. It asks once for what only you know: what you do and for whom, your photos, and your real prices, dates and numbers. It never invents them.
2. It lists what breaks each of ten rules: flat colors, no italic word in headlines, no small label above headings, no pills or badges, a clear headline, real photos, real data, one font and one accent color, one spacing scale, one animation.
3. It fixes them in order, and changes the look only, not how the page works.
4. It shows you a desktop and a phone screenshot. Without both, it does not call the page done.

To keep something a rule forbids, say so, for example "keep the badge".

### Security audit
Say "run a security audit" or use `/harness-security`. It only reads: it attacks nothing, fixes nothing by itself, and touches a running site only at a local or staging URL you give it.
1. It compares the versions you really have installed with known vulnerabilities, using the stack's own tool (such as `npm audit`) and the official sources.
2. It checks secrets, settings and code, then what is special to your project: permissions, tenant separation, money.
3. For a site or an API it goes through a list of basic protection (`site-baseline.md` in the skill's folder): 50 rules for every site, and groups for shops, multi-tenant systems, APIs, AI features, WordPress, user content and sensitive data. It proposes the settings; it does not turn them on by itself.
4. It shows the findings by severity. `confirmed` means there is evidence; `possible` names the check that would settle it.
5. It asks what to save: the report, bugs, or roadmap rows.

If the repository is public it warns you before it saves open findings. A secret's value is never written. The audit does not prove that a project is safe, and it does not replace a professional penetration test for a sensitive system.

### Three attempts, then stop
The same failure gets at most 3 fix attempts, and the same review finding at most 3 rounds. After that Claude stops, marks the task blocked and tells you what it tried. You decide the next step.

### Antigravity
Install with `--tool antigravity`. Skills go into `.agents/skills/` and the subagents into `.agents/agents/`. Then run `/harness-start`. It merges `.claude/harness/CLAUDE.fragment.md` into `AGENTS.md` and `.claude/harness/hooks.antigravity.json` into `.agents/hooks.json`, after you approve.
- `harness-guard`: the fact gate and git-bypass block on `edit_file`, `write_file` and `run_command`; protected configs ask you first.
- `harness-session`: the last handover at the start of a conversation.
- `harness-checks`: the project checks before the agent stops (up to 3 attempts).
- Turn one off with `"enabled": false` on its entry, or all of them with `HARNESS_HOOKS=off` in the environment.
- Not available: PreCompact (Antigravity's `/compact` keeps state) and the Claude permission rules; use Antigravity's permission preset and sandbox. Hooks fail open on a crash or timeout. If they never fire, put the full path to `.claude/harness/tools/hooks.py` in each command.

### Any other agent
Install with `--tool any` for Cursor, GitHub Copilot, OpenCode, Windsurf or any agent that reads `AGENTS.md` and `.agents/skills/`. Cline uses `--tool claude`. [AGENTS-COMPAT.md](AGENTS-COMPAT.md) has the full table. Merge `CLAUDE.fragment.md` into `AGENTS.md`, then ask the agent to run harness-start. The rules are guidance for these agents, so add the checks below.

### Checks at commit and in CI
They work with every agent and every person. `/harness-start` installs them after you approve, or copy them yourself:
- `.claude/harness/templates/pre-commit`: runs the `stop` checks before each commit and blocks it if one fails. Git does not share hooks, so each clone needs a copy. `--no-verify` skips it. It checks the staged files in a temporary copy without ignored folders: if a check needs `node_modules` or similar, remove `--index` from the hook, and it checks your working folder instead.
- `.claude/harness/templates/harness-ci.yml`: the same checks on GitHub. Copy it to `.github/workflows/harness.yml`, add your project's setup, and make it a required check. Without that, a failing run does not stop a merge.

### Is a hook really running?
For a read-only session use native plan mode when the hook receives `permission_mode=plan`, or launch with `HARNESS_READ_ONLY=1` for tools without that signal. Unset it before implementation. This skips Stop checks (no success recorded), tracing and checkpoints, blocks hooked edits and acknowledgments, and preserves session context and Git bypass checks. Shell commands are not sandboxed. A text-only request cannot reliably signal hook mode. Without that signal configured Stop commands can still run.

For diagnostics only, start a session with `HARNESS_TRACE=1` and run `python .claude/harness/tools/validate.py --audit`. Missing timestamps do not prove a hook never ran.

## 10. Rules worth knowing
- **Closed is earned.** A feature is closed only with passing evidence at the exact revision tested and an accepted closure. Closed does not mean deployed.
- **No invented results.** Failed or not-run checks stay visible in status and handover.
- **History stays.** Evidence and accepted decisions are never edited; corrections are new records.
- **Move before remove.** Plan, approval, move, relink, verify, then archive. Permanent deletion only on a separate explicit request.
- **No overwrite on install.** Updates are merged by hand.
- **Your project rules win.** The harness adds to `CLAUDE.md`; it does not replace it.

## 11. Updating and removing the harness
- **Update.** Commit your work first. Then run the same npx command in the project. It sees the harness is already there and switches to update:
  ```powershell
  npx github:mgsm20101/harness#v2.4.0
  ```
  (or `.\install.ps1 -Target <project> -Source https://github.com/mgsm20101/harness.git -Ref v2.4.0 -Update -Apply`)

  It shows the plan first: new files, files it will update, and files it will keep. Then:
  - Harness files you never changed are replaced. The old copy is backed up in `.claude/harness/.state/updates/<date>/backup/`.
  - Files you changed are kept as they are. The new version is placed in `.claude/harness/.state/updates/<date>/new/` for you to merge. Ask Claude: "merge the harness update in .claude/harness/.state/updates/<date>".
  - `checks.json` and everything in `docs/` are your project data and are never replaced.
  - `.claude/harness/HARNESS-VERSION` shows the installed version.

  Rules that the installer turned on are updated with the rest. If you merged `CLAUDE.fragment.md` by hand, use `--enable rules` and remove your older copy. Then restart your agent. Git ignores `.claude/harness/.state/updates/`; delete it when you no longer need the backups.
- **From 1.x to 2.x.** The same command also moves the project to the new layout. `docs/harness/` and `tools/harness/` go away: the harness moves into the agent folder, records into `docs/.records/`, and each feature's spec, plan and tasks into `docs/features/`.
  - The preview lists every move and every line it will change in your files (settings, git hook, CI, links, scripts). Nothing is written before you confirm.
  - A script you changed or added in `tools/harness/` stays there and is listed.
  - If a check after the move fails, the project is restored by itself. To undo it later, use `--rollback` (below).
  - **Restart your agent right after it.** A session that was open may still call the old hook paths, and Claude Code then blocks its tools.
- **Remove.** Delete only the harness files you have checked (`.claude/skills/harness-*`, `.claude/agents/harness-*`, `.claude/rules/harness.md` or the marked block in `AGENTS.md`, `.claude/harness/`). Remove the hooks first (next point), or they will block the agent. Keep `docs/.records/` if you want the history.
- **Remove only the hooks.** In `.claude/settings.json` delete every hook entry that runs a script in `.claude/harness/tools/` (`hooks.py` and `check.py`; in Antigravity: `.agents/hooks.json`), and the harness ask and deny rules. Then run `python .claude/harness/tools/validate.py --audit` to confirm they are gone.

## 12. Troubleshooting
| Problem | Fix |
|---|---|
| Commands don't appear | Restart your agent at the project root; check `.claude/skills/harness-*/SKILL.md` exists (`.agents/skills/` for Codex, Antigravity and `any`); look for a skill with the same name in another scope. |
| Install says "Conflict; no files installed" | A file already exists with different content (often an older version). Compare and merge by hand. |
| `Python 3.10+ not found` | Install Python, or make sure `py -3` or `python` works in the terminal. |
| A helper returned nothing | Look for its result file under `docs/.records/runs/`. If it is missing, the stage is blocked: ask Claude to rerun that stage. |
| Validator: "exact revision required" | Put the real commit hash (`git rev-parse HEAD`) in the record, not HEAD or latest. |
| Validator: "unfilled template placeholder" | A registered file still has `[Fill from actual project evidence.]`; fill it in or unregister it. |
| `scan.py` shows many UNREGISTERED files | Run `/harness-sync`; Claude registers the governed ones and lists the rest as not governed. |
| Too many grill questions for a small task | Say "small change" in the request for a focused interview, or "enough" at any point; open items are recorded as assumptions. |
| `version.py`: "inconsistent versions" | Two version files disagree (for example package.json and a .csproj). Decide the right one and align them before releasing. |
| Validator: "version already used" | Every release needs a new version; a withdrawn release keeps its number. |
| Refinement loop keeps going | It stops after 5 rounds at most, or earlier if a round changes nothing, and explains what is left by type. Accept those types, ask for 1 to 3 extra rounds on the rest, or move them out of scope. |
| An edit is blocked by the fact gate | Expected once per file set: Claude gives the 4 facts and retries. For many files not changed yet, it gives their facts and runs `python .claude/harness/tools/hooks.py ack <file> ...`. Exempt folders through `guard.exempt` in `checks.json`. |
| A git command is blocked but skips no hooks | The check reads the command text and can be wrong. Rephrase the command, or set `HARNESS_HOOKS=off` in `.claude/settings.local.json` for that step and turn it back on after. |


### Claude session names and diagnosis

The project hook template adds a UserPromptSubmit handler for /setup-harness, /harness-start and /harness-plan. Existing custom titles are preserved. The handler uses the project folder plus a fixed phase label. For /harness-plan FEAT-012, a registered title for that ID can provide the topic. Store only a title approved for display in that field. Prompt arguments are never copied into the title. The title stays stable for the session. Use /rename to revise it, or set HARNESS_SESSION_TITLES=off to disable automatic naming alone.

For a first /setup-harness invocation before project hooks exist, optionally launch Claude with --settings pointing at a temporary JSON file whose hooks.UserPromptSubmit entry runs Python with an absolute path to the trusted .claude/harness/tools/hooks.py script and the session-title argument. No user settings merge is needed. A minimal settings file is shown below. Replace the sample absolute path with the script location. If the hook is unavailable use /rename.

```json
{
  "hooks": {
    "UserPromptSubmit": [{
      "hooks": [{
        "type": "command",
        "command": "python",
        "args": ["C:/path/to/.claude/harness/tools/hooks.py", "session-title"],
        "timeout": 10
      }]
    }]
  }
}
```

Use /harness-doctor or `python .claude/harness/tools/validate.py --audit --json` to see configured hook sources and overlapping project, user and known plugin skill scopes. Configuration alone leaves runtime status unknown. Claude does not expose every managed setting or plugin activation state to this audit. Manual titles and native session IDs remain Claude data. The Harness resolves scoped handovers using workspace, branch and native session ID, and asks which task to resume if several match.


### Compatibility preview and upgrade rollback

Use `python tools/install.py --tool codex --capabilities` from the installer source to inspect the selected adapter. It reports install paths and available templates. Runtime detection remains unverified until you run the agent. For a reader-only agent, use the manual entry in CLAUDE.fragment.md and follow the referenced Markdown and checks inline. If Git or independent review is unavailable, record that limitation.

Preview upgrades with `python tools/install.py --target <project> --tool <agent> --update`. Add `--apply` to apply. Review custom files left in place and proposals in .claude/harness/.state/updates/<transaction>/new. Hooks and root instruction merges remain separate. The installer records managed changes and backups for transactions it creates. In Antigravity CLI, the hook process may start outside the workspace. Use absolute Python and script paths when preparing the local hook merge, and confirm narrow command permissions for those paths.

Preview recovery with `python tools/install.py --target <project> --rollback <transaction>`. Add `--apply` to restore upgraded files and remove unchanged files added by that upgrade. Project data and custom files are excluded, except in the move from 1.x, which restores every file it moved or changed. A conflict stops preflight if a managed file or its backup changed. Resolve conflicts explicitly. Roll back in reverse upgrade order and keep the transaction directory until verified. Old backups without a manifest need manual review. Do not use a transaction manifest received from an untrusted source.

### Project check discovery

Run `python .claude/harness/tools/project_profile.py --root .` to classify the project and propose commands. Pass repeated `--changed relative/path` arguments to report affected packages and known dependents. It reads Node scripts, Makefile targets and simple CI steps, and maps local package dependencies and literal .NET ProjectReference entries. Proposals are unverified and no commands are executed. Custom CI syntax, other dependency graphs and package-manager conventions may need manual interpretation. For nested packages, set the check's cwd to an existing path relative to the project root.


### Focused resume and quality measurements

Set HARNESS_FOCUSED_CONTEXT=1 for a session to use the optional focused resume summary. It reads the active scoped handover, linked accepted decisions, task paths and evidence, and checks current snapshot evidence before showing it. PreCompact stores per-session source fingerprints under .claude/harness/.state/checkpoints. The current summary and any changed source warnings are computed at resume. Re-read flagged sources such as the project map before relying on them. No transcript is stored by Harness. Unset the variable to return to the legacy summary. The planning safeguards still apply.

Run learn.py without --apply to preview an observation. Repeating an existing source has no effect on Seen. Approval of a lesson as a rule or a check is separate from recording it. Use evals.py --compare BASELINE CANDIDATE --json to compare matching agent, model, scenario and route groups and inspect sample counts. Unavailable runs are visible and excluded from rates and medians.
