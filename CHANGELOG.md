# Changelog
All notable changes to the harness package. Format: Keep a Changelog. Versions: Semantic Versioning, bumped by change class (`major` → MAJOR, `feature` → MINOR, `small` → PATCH; see `payload/docs/harness/WORKFLOW.md`).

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
