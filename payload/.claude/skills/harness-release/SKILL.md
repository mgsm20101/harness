---
name: harness-release
description: "Use when shipping closed work as a new version: picks MAJOR, MINOR or PATCH from the change class of each closed feature (big feature, small function, breaking change), updates every version file and the CHANGELOG, verifies the release and asks before tagging."
---

# harness-release

Read `.claude/harness/POLICY.md`, `.claude/harness/WORKFLOW.md` (Change class section) and the project's own release rules first. The project's rules win: if it has its own release process, follow that and use this skill only to fill the gaps.

## 1. Collect
1. Find the last release: the registry record of `kind: release` with status `released` and the highest version. If there is none, this is the first release; the base is the version currently in the files.
2. List the work since then: every `closed` feature, and every `fixed` or `closed` bug, not yet linked to a released release, with its `class` (from the run record or the feature narrative). Run `python .claude/harness/tools/scan.py --root . --since <last release revision>` to catch changes that no record covers.
3. Stop and report if any included feature is not closed, has stale evidence, or the scan shows code changes that no record explains. Nothing ships that was not verified.

## 2. Decide the version
1. Re-check each class against the real diff: removed or renamed public APIs, commands, config keys, database columns, file formats or behaviours mean `major`, whatever the original class was. Escalate any reclassification to the user.
2. The release class is the largest class in the release. Compute the next version with `python .claude/harness/tools/version.py --root . --class <class>`. It also lists every version file found and fails if they disagree. Fix that first, with the user's agreement.
3. Show the user: current version → next version, the class, and the list of features/fixes with their own classes and reasons. The user may override; record who overrode and why.

## 3. Prepare
1. Update every version source the tool found (and any the project map lists, such as app manifests or about screens) to the new version. Change nothing else in those files.
2. Update `CHANGELOG.md` at the project root (create it if missing, in Keep a Changelog style): a new `## [x.y.z] - YYYY-MM-DD` section with `Added`, `Changed`, `Fixed`, `Removed`, `Security` and `Breaking` as needed. Each line in user language, with its feature ID. For `major`, also write migration notes: what breaks and exactly what users must do.
3. Create the release record from `.claude/harness/templates/release.md` at `docs/.records/releases/REL-NNN.md` and register it: `kind: release`, `status: draft`, `version`, `class`, `revision`, and `links` to every included feature.

## 4. Verify
Run the project's real build and full test suite at the prepared revision and record them with harness-evidence, linked to the release. Run `python .claude/harness/tools/validate.py --root .`. A failure keeps the release `draft`.

## 5. Ship (only with the user's yes)
Ask before each outward or history-changing step, separately: commit the release changes, create the tag `vX.Y.Z`, push, publish a package or deploy. Do only what the user approves. After the tag exists, set the release record to `released` with the exact revision and tag. Deployment is a separate fact from release: record it only when it actually happened.

## Hotfix
A hotfix is a `small` change on the released version: branch from the release tag if the project works that way, fix with the normal workflow, and release as PATCH. Never reuse a version number. A wrong release is `withdrawn` and fixed by a new version, not rewritten.

Report: old → new version, class and why, included IDs, CHANGELOG section, evidence IDs, what was committed, tagged, pushed or deployed, and what is waiting for the user.

Preserve unrelated content. No automatic commits, tags, pushes, publishing, deployment or deletion.
