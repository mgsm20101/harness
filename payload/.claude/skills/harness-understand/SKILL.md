---
name: harness-understand
description: "Use when first meeting a codebase, before planning work in an unfamiliar area, or when the project map is missing or stale (افهم المشروع, اشرحلي المشروع كله): builds or refreshes docs/.records/PROJECT-MAP.md from the actual code."
---

# harness-understand

For planning or inspection only, use **draft-only** mode. This overrides every later write instruction, including nested skills. Return map findings in chat without creating or refreshing PROJECT-MAP.md.

Read `.claude/harness/POLICY.md` and the project's own instructions (root and nested CLAUDE.md / AGENTS.md) first. This skill is read-only for the project's code: it only writes the project map and its registry record.

## Goal
A reader (human or agent with no chat history) can open `docs/.records/PROJECT-MAP.md` and know what the project is, how it is built, tested and run, where things live and what is still unknown — every statement backed by a file path.

## Procedure
1. **Scope.** Whole project, or one area the user names. For a refresh, read the existing map and its `revision`, then list files changed since that revision (`python .claude/harness/tools/scan.py --root . --since <revision>`) and re-examine only the affected sections.
2. **Explore.** For a large codebase or several independent areas, delegate each area to the `harness-explorer` subagent (one brief per area, with a result-file path under `docs/.records/runs/<RUN-ID>/explore-<area>.md`) and collect their HARNESS-RESULT blocks as described in harness-workflow. For a small one, explore inline. Either way, cover:
   - purpose and users, from README, docs and the code itself;
   - stack and versions, from manifests and lock files (package.json, *.csproj, pyproject, go.mod, pom.xml…), never from guesswork;
   - directory map: top-level folders and what each owns;
   - entry points, main modules and the data flow between them;
   - build, test, run and lint commands, taken from scripts, CI files and docs; mark each as `observed` (you ran it) or `documented` (only read);
   - conventions: naming, layering, error handling, test layout, formatting rules found in config;
   - external integrations: databases, APIs, queues, auth, environment variables (names only, never values or secrets);
   - existing specs, plans, ADRs and test records with their canonical paths, for registration via harness-start;
   - risks and hotspots: very large files, missing tests, TODO/FIXME clusters, deprecated dependencies — only with evidence.
Use `python .claude/harness/tools/project_profile.py --root .` for read-only proposals. Add repeated `--changed` paths to see affected packages and known dependents. Commands and cwd listed by the profile are candidates; read their definitions and confirm the project policy before running or recording them. Record a custom check for unknown projects. Do not infer tests solely from the technology name.

3. **Verify.** Run at most the project's documented, side-effect-free commands (for example a test or build listing) when the user's request allows execution. Never install packages, migrate databases or call external services.
4. **Write.** Create or update `docs/.records/PROJECT-MAP.md` from `.claude/harness/templates/project-map.md`. Preserve sections a person wrote by hand. Put every unknown in the Unknowns section instead of guessing.
5. **Checks.** If `.claude/harness/checks.json` has no checks, propose entries from the observed test, lint, type-check and build commands, for example `{"name": "test", "command": ["npm", "test"], "on": ["stop", "manual"], "timeout": 600}`. Use the list form, never a shell string with `&&` or pipes. Put slow suites in `manual` only. Show the proposal and write it after the user approves, then run `python .claude/harness/tools/check.py` once and report the result.
6. **Register.** Register or update the map as `kind: document` with `revision` set to the exact commit or tree digest it describes and `updated` set to today. Validate with `python .claude/harness/tools/validate.py --root .`.

Report: map path, revision, areas covered, commands observed versus only documented, and the top unknowns. Recommend the next harness skill (usually harness-start or harness-workflow).

Preserve unrelated content. No automatic deletion, installation, commits, publishing or wholesale replacement.
