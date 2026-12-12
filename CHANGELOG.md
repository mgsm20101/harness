# Changelog
All notable changes to the harness package. Format: Keep a Changelog. Versions: Semantic Versioning, bumped by change class (`major` → MAJOR, `feature` → MINOR, `small` → PATCH; see `payload/docs/harness/WORKFLOW.md`).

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
