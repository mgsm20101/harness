# Verification
Version 1.4.0 checked 2026-12-09 on Windows 11 with Python 3.14 and git.

- 1.4 additions: `scan.py` reports a missing registered file with its same-name candidate and an unregistered document without writing anything; in a git fixture it reports a `git mv` rename with the affected IDs, an untracked file, a closed feature as stale after code changed, and refuses a `--since` value that looks like a git option. Fifteen skills and five agents pass the structure checks. 21 unittest checks pass in total.
- Not tested in 1.4: harness-understand and harness-sync run by Claude Code on a real project, including the approve → move → relink → verify → archive sequence.

1.3 checks (still included in the 21):
- 19 unittest checks passed: preview has no writes; repeat install preserves bytes; conflicting files abort before writes; missing payload fails; a link above the target root is allowed (the macOS `/var` case) while a link inside the target is refused (exercised with a directory junction on Windows); validator is read-only; valid closure passes; missing coverage, stale/failed evidence, unknown references, duplicate IDs, unsafe paths, unaccepted closure and unfilled `[Fill from actual project evidence.]` placeholders fail; archived closed features remain checked; thirteen skill frontmatter shapes pass; four agent files carry the `HARNESS-RESULT` return contract; every package file is LF-only.
- `install.ps1` checked by hand: preview writes nothing; apply from the local folder and from a `file://` git clone installs 40 files and runs the validator; a git install over a local install reports 0 new files (identical bytes); the staging clone is removed.
- Validator on the starter payload: 0 errors, 1 expected warning (empty registry).

Not tested in 1.3: `install.sh` (no POSIX shell was available in the checking session); cloning from a real remote host; live Claude Code discovery of the agents and skills; the orchestrator, subagent return handling and SWOT refinement loop in a real Claude Code session (the scenarios in WORKFLOW-EVALS.md are still manual); Linux/macOS runtime; concurrent filesystem mutation during installation.

Earlier versions: 1.2 replaced provider orchestration with bundled procedures; 1.0 had an independent read-only usability/code review. Registry checks do not prove narrative accuracy, reviewer authority, revision provenance or semantic acceptance. Empty starter registry intentionally emits a warning and is not project readiness.
