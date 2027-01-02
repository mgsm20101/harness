# Changelog
All notable changes to the harness package. Format: Keep a Changelog. Versions: Semantic Versioning, bumped by change class (`major` → MAJOR, `feature` → MINOR, `small` → PATCH; see `payload/.claude/harness/WORKFLOW.md`).

## [2.4.0] - 2027-01-02
Class: feature. A list of basic protection for sites and APIs.
### Added
- `harness-security/site-baseline.md`: 50 rules for every site and 32 for shops, multi-tenant systems, APIs, AI features, CMS sites, user content and sensitive data, each marked Must or Should, with the sources.
- The security audit goes through the list and reports each row as pass, fail, not checked or not applicable; the report template has a section for it.

## [2.3.0] - 2026-12-31
Class: feature. A page design skill.
### Added
- `harness-ui`: ten fixed design rules. It lists what breaks each rule, fixes them in order without changing behavior, and shows desktop and phone screenshots before the page is called done. It asks for the headline facts, photos and data that are missing and never invents them.
- `harness-implement` applies the same rules when a task creates or restyles a page.

## [2.2.0] - 2026-12-31
Class: feature. A security audit skill.
### Added
- `harness-security`: a read-only audit. It compares installed versions with live advisories, then checks secrets, settings, code and business logic. A finding is `confirmed` only with evidence, a secret's value is never shown, and nothing is saved before the user chooses. It warns before open findings are saved in a public repository.
- `known-patterns.md` in the skill: what to look for in each stack, with example advisories and fixed versions. `templates/security-audit.md` for the report, saved in `docs/.records/security/`.
- `learn.py` accepts a CVE or GHSA ID as a lesson's source.
### Fixed
- `validate.py` and `learn.py` crashed when `LESSONS.md` had a lesson with a measured outcome, such as `effective (EVD-001)`.
- `test_every_shell` used the project of the running Claude Code session instead of the test project, so it failed inside Claude Code.

## [2.1.1] - 2026-12-31
Class: small. Symmetric multi-tool update detection and faster modular test suite.
### Fixed
- `installed_tools()` in `tools/install.py` now detects all installed tool layouts (`claude`, `antigravity`, `codex`) symmetrically during `--update`, regardless of which `--tool` flag was passed.
- `test_pre_commit_template` and `test_hooks_and_commits_work_after_the_move` now skip cleanly when `sh` cannot execute in restricted environments (e.g., Windows sandbox) instead of failing with empty hook output.
### Changed
- Split the monolithic `tests/test_harness.py` into focused test modules (`tests/helpers.py`, `tests/test_install.py`, `tests/test_hooks.py`, `tests/test_layout.py`, `tests/test_danger.py`, `tests/test_enable.py`, `tests/test_routing.py`) and moved the 72-case `test_every_shell` matrix in-process with a 4-shell subprocess smoke test (~41% faster full test run).

## [2.1.0] - 2026-12-30
Class: feature. The agent picks the skill from the user's words, and commands that destroy work are refused or asked about.
### Added
- **Routing.** The rules tell the agent how to recognise a feature, a staged system, a task for later, a bug, a small edit, a status question and a plain question, and when to ask one question. Skill descriptions have Arabic trigger words. `docs/ROADMAP.md` has a template with stages and a "Later" list.
- **`danger.py`**, used by the guard hook in Bash, PowerShell, lean-ctx and Antigravity. Refused: deleting a drive, the home or project folder, a system folder or `.git`; force push; `DROP DATABASE`; formatting a disk. Asked, with what would be lost: deleting folders, discarding uncommitted changes, unmerged branches, `DROP TABLE`, `TRUNCATE`, `DELETE` or `UPDATE` without `WHERE`, Docker volumes, `terraform destroy` and similar.
- A change that removes more than half of a file longer than 50 lines is asked about.
- **`--enable rules,hooks`** in every installer. Rules go to `.claude/rules/harness.md` or a marked block in `AGENTS.md`; hooks are merged into `.claude/settings.json` or `.agents/hooks.json`. Previewed first, existing content stays, covered by `--rollback`. Later updates keep the rules current. `npx` asks about it.
- `validate.py --audit` checks that the rules are loaded, and lists overlaps with personal `plan-task`, `groom-task`, `plan-project` and `bug-task` skills. Harness skills come first in a project that has the harness.
### Changed
- `settings.harness.json` no longer denies `rm -rf`, `git reset --hard` and `git clean -fd` outright: the hook refuses or asks, depending on the target.
### Fixed
- The git-bypass check stopped reading a command at a `#` inside a word, so what came after it was not checked.
### Upgrade
- Run the update with `--enable rules,hooks`, then restart the agent. If you merged the older rules into `CLAUDE.md` or `AGENTS.md` by hand, remove that copy; the installer points it out.
- Older deny rules for `rm -rf` and `git reset --hard` in your settings stay, and they win over the question. Remove them if you prefer to be asked.
### Known limits
- The check reads the text of a command. It does not see a script that deletes from the inside, an alias or a command built while running, and it lets a command pass if it cannot read it.
- The large-rewrite question does not cover Antigravity, whose input format for file contents was not confirmed.

## [2.0.0] - 2026-12-29
Class: major. A clean project folder: the harness lives in the agent folder and `docs/` holds the user's documents.
### Changed
- **Paths (breaking).** `docs/harness/` and `tools/harness/` became `.claude/harness/` for Claude Code and `.agents/harness/` for other agents. A project with both has one harness folder, used by both.
- Records moved to `docs/.records/`, status to `docs/STATUS.md`, bugs to `docs/bugs/`, and the spec, plan and tasks of a feature to `docs/features/`.
- A new install writes nothing in `docs/`. The registry, lessons and status are created with their first content; a missing registry means no records yet, but a committed one that disappeared is an error.
- Hook state and update backups moved from `.harness/` and `.harness-update/` into the harness folder, which ignores them in git by itself.
- Only the chosen agent's hook template is installed. An update covers every agent the harness is installed for, so they stay on one version.
### Added
- `--update` moves a 1.x project to this layout in one transaction: a preview of every move and changed line, new files before old ones are removed so hooks keep working, a check afterwards that restores the project if it fails, and `--rollback`.
- A warning when git ignores the harness folder, because the pre-commit check and CI need it.
### Upgrade
- Commit first, run the update, read the preview, then **restart the agent**: an open session may still call the old hook paths.
- Scripts that build a harness path from pieces are not found automatically. The preview names files that still mention an old path.
- A script you changed or added in `tools/harness/` stays there and is no longer used by the harness.

## [1.13.1] - 2026-12-27
Class: small. The guards also cover lean-ctx tools.
### Fixed
- Claude Code: the fact gate and the git-bypass block did not run for the lean-ctx MCP tools, so `ctx_shell` could run `git commit --no-verify` and `ctx_patch` could edit code without the facts. They now cover `ctx_patch`, `ctx_edit`, `ctx_refactor` (changing actions), `ctx_shell`, `shell`, `ctx_execute` and calls through `ctx_call`. A batch over several files is one block.
- An edit of a protected config or harness file through lean-ctx asks you first, and plan mode blocks lean-ctx edits in the project.
### Changed
- `validate.py --audit` reports a miss when lean-ctx is in use and the guard hook does not cover it.
### Upgrade
- `settings.harness.json` has a third `PreToolUse` entry. The installer does not write `.claude/settings.json`: run `/harness-start` again to merge it.
### Known limits
- The permission rules in the template name native tools (`Bash(...)`, `Read(...)`), so they do not limit `ctx_shell` or `ctx_read`. lean-ctx in other agents and other MCP servers is not covered.

## [1.13.0] - 2026-12-27
Class: feature. Checks and evidence that cannot pass by accident, risk-based workflow, session names, upgrade rollback, measured lessons.
### Added
- `check.py --strict`: no configured check is `NOT_CONFIGURED` (exit 1), not a pass; an approved `strict_exception` is reported as `SKIPPED`. Checks accept `cwd` and `test_count_pattern` (zero tests is a failure).
- `check.py --index`: checks the staged files in an isolated copy. The pre-commit template uses it.
- `validate.py --strict`, `--base` and `--snapshot`: a closure is tied to a content fingerprint and needs typed evidence. A closed bug needs a regression test or an approved manual verification.
- Fast, Standard and Strict workflows chosen by risk, separate from the change class; red/green evidence and an integrated review record for work that uses them.
- `harness-doctor` skill and a wider `validate.py --audit`: hook sources, skills supplied twice, overlaps with Superpowers and ECC.
- Session titles in Claude Code for `/setup-harness`, `/harness-start` and `/harness-plan`. A name you chose is kept; `HARNESS_SESSION_TITLES=off` turns them off.
- Handovers matched by workspace, branch and session; several matches are listed, never guessed. Optional focused resume with `HARNESS_FOCUSED_CONTEXT=1`.
- Installer `--capabilities` and `--rollback`, with a manifest per upgrade; `project_profile.py` suggests check commands and never runs them.
- `learn.py` records a repeated lesson once, with "Last seen" and "Outcome"; `evals.py --compare` compares two versions under the same conditions.
### Changed
- Planning only means no writes: nothing is saved before permission, and with plan mode or `HARNESS_READ_ONLY=1` the hooks write no state and block edits in the project.
- The harness-ci.yml template uses strict validation and strict checks. **A project with no `manual` check now fails in CI** until it adds one or records an exception. Projects that copied the older template keep it until they copy the new one.
- The pre-commit template has no ignored folders such as `node_modules` in its copy. Remove `--index` from the hook if a check needs them.
- Hook timestamps in `.harness/hooks-seen.json` are recorded only with `HARNESS_TRACE=1`.
- A hint is never promoted to a rule by counting; promotion needs approval. `LESSONS.md` has 2 more columns; older tables stay valid.
- `scan.py` confirms a move only from a git rename or unique content; a matching name is a suggestion.
### Fixed
- A pre-commit check passed when the fix was only in the working tree, not staged.
- The third Stop failure disappeared from the next session; "Incomplete" in a run record was read as complete; a missing evidence link crashed the validator.
- Antigravity Stop hook: ignores non-idle events and counts attempts by execution number.
### Known limits
- See VERIFICATION.md for what was not tested live. harness-ci.yml has not run on GitHub yet.

## [1.12.1] - 2026-12-26
Class: small. Fixes found while drawing the documents as diagrams.
### Fixed
- `check.py --hook` skipped the project checks after a pass although the code had changed, when the change was in an untracked file, was already committed, or was staged before the first commit. The fingerprint now covers the commit and the content of untracked files; before the first commit the checks always run.
- `HARNESS_HOOKS=off` now turns off the Stop hook too, as the guides said. The pre-commit hook and CI still check.
- WORKFLOW.md: the Release row is inside the stage table; the bug path is on its own line and includes release and handover.
- `triaged` has a meaning: harness-bug sets it when the user chooses "Later". `open` means no decision yet.
- GUIDE.en, GUIDE.ar, WORKFLOW, INTEGRATION and README no longer say the harness needs Claude Code; the user-scope folders of Antigravity and `any` are listed.

## [1.12.0] - 2026-12-22
Class: feature. Works with any agent, not only the ones with an adapter.
### Added
- Installer `--tool any` (npx, `install.ps1`, `install.sh`): skills in `.agents/skills/`, no subagents, `AGENTS.md`; user scope in `~/.agents/skills`. An unknown tool name now points to it.
- `docs/harness/AGENTS-COMPAT.md`: the install option per agent, equivalents and fallbacks for the tools that skills name, and how to add hooks for a new agent.
- `docs/harness/templates/pre-commit` and `templates/harness-ci.yml`: the project checks at commit and on the server. harness-start installs them after approval and never replaces an existing hook.
- `.harness/hooks-seen.json`: each harness hook records when it last ran; `validate.py --audit` prints it, or "configured, but never ran".
- `hooks.py probe`: records the field names and types of an unknown agent's hook input in `.harness/probe.jsonl`; no values except the event and tool names.
- `validate.py --audit --tool any` (detected automatically): AGENTS.md rules, skills, stop checks, pre-commit, CI, secrets.
### Changed
- `CLAUDE.fragment.md` reads correctly in `AGENTS.md` for any agent. If you merged it before, merge it again.
- The audit detects the tool from the installed files, so a Codex install is now audited as `any`.
### Known limits
- Without hooks the rules are guidance; a pre-commit hook can be skipped with `--no-verify`; CI stops a merge only as a required check.
- No Codex, Copilot or Cursor hook adapter yet: each needs a probe from a real run first.
- The 1.11 live checks in Antigravity are still not run.

## [1.11.0] - 2026-12-15
Class: feature. Google Antigravity support, checked against its official docs (hooks, skills, custom agents, rules).
### Added
- Installer `--tool antigravity` (npx, `install.ps1`, `install.sh`): skills in `.agents/skills/`; the subagents converted into `.agents/agents/` with Antigravity tool names (`read_file`, `edit_file`, `write_file`, `run_command`), `subagent: true` and `mainAgent: false`; user scope in `~/.gemini/config/skills`. Known hashes include the converted files, so `--update` recognises them.
- `docs/harness/hooks.antigravity.json`: named hooks `harness-guard` (PreToolUse on `edit_file|write_file|run_command`), `harness-session` (SessionStart) and `harness-checks` (Stop). harness-start merges it into `.agents/hooks.json` after approval; `"enabled": false` turns one off.
- `hooks.py` reads Antigravity payloads (`toolCall`, `conversationId`, `rootConversationId`, `workspacePaths`) and answers with JSON on exit 0: `deny` for the fact gate and git bypass, `force_ask` for protected configs and `.agents/hooks.json`, `auto_approve` for `hooks.py ack`, and `injectSteps` at SessionStart. A child conversation gets the delegated-brief wording.
- `check.py --hook` reads the Antigravity Stop event: `{"decision": "continue"}` on failure, `stop` after 3 attempts, skipped for cancelled, errored or budget-limited turns.
- `validate.py --audit --tool antigravity` (detected automatically): the 3 harness hooks present and enabled, skills in `.agents/skills`, harness rules in AGENTS.md, secrets in AGENTS.md and the hooks files, other hooks as information.
- Antigravity lines in harness-grill (`ask_question`), harness-plan (Planning mode and the implementation plan), harness-workflow (`invoke_subagent`) and harness-start; 3 new scenarios in WORKFLOW-EVALS.md.
### Known limits
- No PreCompact in Antigravity; the Claude permission rules do not apply there; hooks fail open on a timeout or crash; writes through `run_command` skip the fact gate. The live checks (hook working folder, `python` on Windows, deny reason shown, SessionStart injection, Stop frequency, subagents, AGENTS.md loading) are not run yet.

## [1.10.0] - 2026-12-12
Class: feature. General harness mechanisms adapted from [affaan-m/ECC](https://github.com/affaan-m/ECC) (MIT), rewritten in Python stdlib; no ECC code is copied.
### Added
- `tools/harness/hooks.py`, one stdlib script with four subcommands (`guard`, `ack`, `session-start`, `precompact`); it fails open on any unexpected error, and only a deliberate block exits 2.
- Fact gate (PreToolUse on `Edit|Write|MultiEdit|NotebookEdit`):
  - the first edit of a gated code file in a session is blocked once per file set (the target plus gated files changed in git, up to 15);
  - the agent states who uses it, which public API changes, the data format, and the user's instruction or its delegated brief quoted, then retries; the retry to any file of the pending set clears the whole set;
  - exempt globs in `checks.json` `guard.exempt` (tests, snapshots, generated, dist, build); migrations stay gated; `["**"]` turns only the gate off;
  - `python tools/harness/hooks.py ack <file> ...` clears files not changed yet.
- Git hook-bypass block (PreToolUse on `Bash|PowerShell`): `--no-verify` and its prefixes, `-n` in a commit flag cluster, `-c`/`--config-env core.hooksPath`. Best-effort static parsing, with deny rules as a second layer.
- Ask rules for lint and format configs, `docs/harness/checks.json`, `.claude/settings*.json` and `tools/harness/**`.
- Session memory: a SessionStart hook injects the latest session's next action, an open run, failing checks and matching `rule` lessons (at most 2,000 characters); a PreCompact hook writes `.harness/checkpoint.json`.
- `validate.py --audit [--home DIR] [--json]`: harness hooks, checks, rules and session presence; config security (`bypassPermissions`/`dontAsk`, `Bash(*)`, `HARNESS_HOOKS=off` committed in the shared `settings.json`, secret-like strings reported as file:line and pattern name only); other hooks as information; top 3 actions. Exit 1 only for a security finding. harness-status and harness-start run it.
- Off-switch: `HARNESS_HOOKS=off` in `.claude/settings.local.json` turns every harness hook off. The guides list the entries to delete for full removal.
- Second critic (B) for `major` changes: one confirmation pass after critic A converges, `B-` issue prefix, shared 5-round limit; the same pattern in the `major` review stage.
- Silent-failure lens in review: empty catches, swallowed errors, fallbacks that hide failure, lost stack traces, missing timeouts or rollback.
- 8 new scenarios in WORKFLOW-EVALS.md.
### Changed
- `LESSONS.md` gains Status (`hint`, `rule`, `superseded`) and Seen; older 7-column tables still validate and harness-learn upgrades them after approval. A hint seen twice becomes a rule; a rule seen twice is proposed for promotion. harness-handover proposes lessons at session end.
- Stall detection compares issue locations and types, for every change class.
- `templates/session.md` gains "What worked", "What did not work and why" and "Not tried yet"; harness-workflow suggests `/compact` at stage boundaries.
- `settings.harness.json` gains the four hook entries with timeouts, the new ask and deny rules, and allows for `hooks.py ack`.
- `CLAUDE.fragment.md` carries the fact, config and git-hook rules as text for Codex and other tools.
- Known risks accepted: the hook `args` form and ask-rule anchoring can only be confirmed live; the git check is best-effort; writes through Bash or PowerShell skip the Edit rules and the gate; the gate cannot verify that the facts are true.

## [1.9.0] - 2026-12-10
Class: feature.
### Added
- `tools/harness/check.py` runs the project's own checks from `docs/harness/checks.json`:
  - no shell, with a timeout, and the tail of each failure;
  - exit 2 on failure;
  - `--hook` mode for a Claude Code Stop hook: Claude fixes a failure before finishing, stops after 3 failed attempts in one turn, and skips the run when nothing changed since the last pass.
- `docs/harness/settings.harness.json`:
  - permission rules: deny destructive git and `rm -rf` commands and reading secrets; ask before push and deploy;
  - the Stop hook;
  - harness-start merges it into `.claude/settings.json` only after approval, keeping existing settings.
- `/harness-learn` and `docs/harness/LESSONS.md`:
  - lessons learned (`L-NNN`) are read by start, workflow, plan and review;
  - a lesson is promoted to a check or a policy rule after approval;
  - validate.py checks the table and `checks.json`.
- A 3-attempt limit for the same failure in harness-implement and harness-workflow (3 rounds for the same review finding); then the task is blocked and the user decides.
- Evaluation:
  - `templates/eval-run.md`;
  - `tools/harness/evals.py` (pass rate per harness version and scenario);
  - "How to record a run" and new scenarios in WORKFLOW-EVALS.md.
### Changed
- Plan refinement (harness-refine), based on real use of a "one tool plans, another reviews and writes a fix prompt" loop:
  - up to 5 rounds for `major` and `feature` (was 3); the loop also stops when a round changes nothing;
  - harness-critic gives each issue a weakness type and impact, and writes a revision brief the planner applies;
  - at the end the remaining weaknesses are always explained by type; the user accepts types, asks for 1-3 extra rounds on the rest, or moves them out of scope; a critical issue is decided on its own.
- harness-understand proposes `checks.json` from the observed commands.
- harness-bug and harness-review suggest `/harness-learn`.
- `CLAUDE.fragment.md` carries the lessons, checks, attempt limit and safety rules as text for tools without hooks.
- An update never overwrites `LESSONS.md` or `checks.json`.

## [1.8.0] - 2026-12-10
Class: feature.
### Added
- Planning runs in plan mode: `/harness-plan` calls `EnterPlanMode`, shows the plan through `ExitPlanMode`, and writes the grill record, spec, plan and tasks only after approval. Other tools: read-only mode or an explicit approval gate.
- `templates/plan-review.md`: one fixed layout for showing a plan.
- Grill questions as clickable choices through `AskUserQuestion` (single or multi select, recommended first, "Other" always available), with numbered options in tools without a choice UI.
- Planner and critic return `content:` when they cannot write in plan mode.
- `/harness-bug` and registry kind `bug` (`BUG-NNN`):
  - captures a report with clickable questions (severity, frequency, environments, regression, workaround) and checks for duplicates;
  - then fixes the bug now, keeps it open, or marks it won't-fix or duplicate;
  - a closed bug needs passing regression evidence at its revision;
  - releases refuse unfixed bugs;
  - harness-status lists open bugs.
- Safe update of an existing install (`--update`, `-Update`, detected automatically by npx):
  - untouched harness files are replaced, with a backup;
  - files the project changed are kept, and the new version is staged in `.harness-update/`;
  - `registry.json` and `STATUS.md` are never touched;
  - `tools/known_hashes.json` (built by `tools/build_known_hashes.py`) recognizes every earlier version;
  - `docs/harness/HARNESS-VERSION` records the installed version.

## [1.7.0] - 2026-12-09
Class: feature.
### Added
- Installer `--tool claude|codex` (`-Tool`): Codex gets its skills in `.agents/skills/`, without the Claude-only subagents.
- Installer `--scope project|user` (`-Scope`): user scope installs the portable skills (`harness-grill`) into `~/.claude/skills` or `~/.agents/skills`.
- `harness-grill` works in projects without the harness.
- `npx github:mgsm20101/harness`: interactive installer that asks for the tool (Claude Code or Codex) and the place (this project, or the tool for every project), previews, then installs on confirmation. Flags for non-interactive use. Adds `package.json` and `bin/harness.js`.
### Fixed
- The git wrappers no longer print git's detached-HEAD advice when installing a tag.

## [1.6.0] - 2026-12-09
Class: feature.
### Added
- Change classes `major`, `feature`, `small`, `chore`. The class of each request sets grill depth, refine rounds, review depth and the version bump.
- `/harness-release`: picks the version from the classes of the closed work, updates every version file and `CHANGELOG.md`, verifies, and asks before commit, tag, push or deploy.
- `tools/harness/version.py`: finds version files, checks they agree, and computes the next version.
- Registry kind `release` (`REL-NNN`) with `version` and `class`. The validator rejects reused versions and releases with unclosed features.
- This package now versions itself the same way: `VERSION`, `CHANGELOG.md`, and a release section in the README.

## [1.5.0] - 2026-12-09
Class: feature.
### Added
- `/harness-grill`: one-question-at-a-time interview with recommended answers, the why behind every requirement, and full decision-tree coverage before planning. The planner returns `questions` instead of guessing.
- Bilingual user guide: `docs/harness/GUIDE.en.md` and `GUIDE.ar.md`.

## [1.4.0] - 2026-12-09
Class: feature.
### Added
- `/harness-understand` and the `harness-explorer` agent, which build `docs/harness/PROJECT-MAP.md`.
- `/harness-sync` and `tools/harness/scan.py`: catch up with changed, added, moved and deleted files. Removals follow move → relink → verify, then archive.

## [1.3.0] - 2026-12-09
Class: feature.
### Added
- The main session is the orchestrator. Stage agents (planner, critic, implementer, reviewer) return a `HARNESS-RESULT` block and write a result file.
- `/harness-refine`: plan → SWOT → revise loop.
- `install.ps1` and `install.sh` install from a git URL or a local folder.
### Fixed
- The installer accepts links above the target root (the macOS `/var` case).
- The validator rejects unfilled template placeholders.
- Removed stale wording left over from v1.1.
- The package is LF-only, so git and local installs are byte-identical.

## [1.2.0] - 2026-12-08
Class: feature.
### Changed
- Fully standalone: bundled planning, implementation, review and workflow procedures replace external providers.

## [1.0.0] – [1.1.x]
Earlier releases; no itemized changelog was kept. See `VERIFICATION.md`.
