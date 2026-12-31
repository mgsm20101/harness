---
name: harness-sync
description: "Use when project files changed, were added, moved or deleted outside the harness and its records must catch up (زامن السجلات, نقلت ملفات); also when documents sit in the wrong place or should be removed: relocate them and relink before any removal."
---

# harness-sync

For planning or inspection only, use **draft-only** mode. This overrides every later write instruction, including nested skills. Report candidate changes only. Do not move, relink or register anything.

Read `.claude/harness/POLICY.md` and the project's own instructions first. The scan is read-only; every change this skill makes is to harness records, except approved moves under "Relocate, then remove".

## 1. Detect
1. Find the last sync: the newest registered document whose path ends in `/sync.md`; its `revision` is the baseline. No earlier sync → run without `--since` and say that changes could not be dated.
2. Run `python .claude/harness/tools/scan.py --root . --since <baseline>` (add `--docs` for other document folders the project map lists). Without git the scan still reports missing and unregistered files; record "no git: modified files not detected".

## 2. Classify and update records
The scan is the dry run. Recheck the path and proof before changing a record. Only a reported confirmed_move can be relinked without asking. Do not treat candidate names as proof.
| Finding | Action |
|---|---|
| MISSING with `confirmed_move` backed by a Git rename or unique content match | The file was moved outside the harness. Update the record's `path` and `updated`, and fix links to the old path. Metadata only: no approval needed. |
| MISSING without `confirmed_move`, including one same-name candidate | Do not guess and do not delete the record. Ask the user which file it is, or whether it was removed on purpose; a removed document becomes `lifecycle: archived` with the reason in the sync record. Evidence, closures, accepted ADRs and sessions stay registered as history. |
| UNREGISTERED in its correct place | If it is a spec, plan, task list, ADR, test record or other governed document, register it with the next free ID (check the registry first) and link it. Otherwise list it as "not governed". |
| UNREGISTERED in the wrong place | Propose relocation (section 3). Register it at its final path only. |
| CHANGED registered file (`M`) | Reread it; update `updated`, status and links if the content changed them. A changed requirement or spec invalidates dependent plan and coverage (WORKFLOW.md). |
| CHANGED code with no record | Map it to the feature/tasks it belongs to when clear; otherwise report it. |
| STALE feature | Report that fresh evidence is needed (harness-evidence). Never reopen or close a feature without the user; a closed feature is reopened only through harness-close. |
| Project map older than structural changes (new top-level folders, manifests, build/CI files) | Recommend refreshing it with harness-understand. |

## 3. Relocate, then remove
The order is fixed: **plan → approve → move → relink → verify → remove**. Never delete a file to "move" it, and never remove a file that has not first been moved to its correct place or to the archive.
1. **Plan.** For each file: current path, correct path (from the project map, existing conventions or POLICY), its registry IDs, and every file that references it (search for the old path and the file name).
2. **Approve.** Show the plan to the user and wait for an explicit yes. Removal is a separate yes, asked after the moves are done.
3. **Move.** `git mv` in a git repository (keeps history), otherwise a filesystem move. The destination must not exist: never overwrite; on conflict stop and report.
4. **Relink.** Update the registry `path`, every reference found in step 1, and add a redirect line (old → new) to the sync record.
5. **Verify.** `validate.py` has 0 errors, `scan.py` no longer reports the old path as missing, and a search for the old path finds no live references.
6. **Remove.** Default removal is an archive move: the file goes to `docs/.records/archive/<YYYY-MM-DD>/<original path>` through steps 1–5, and its record gets `lifecycle: archived` with its status kept. Permanent deletion happens only when the user explicitly asks for it after seeing the archived location, and never for evidence, closures, accepted ADRs or session records.

## 4. Record
Write `docs/.records/runs/<RUN-ID>/sync.md` from `.claude/harness/templates/sync.md`, register it as `kind: document` with `revision` = current HEAD (or tree digest), update the dated `STATUS.md` summary, and validate with `python .claude/harness/tools/validate.py --root .`.

Report: baseline and current revision, records added/updated/archived, moves done (old → new), items waiting for the user, stale features, and whether the project map needs a refresh.

Preserve unrelated content. No commits, publishing, installation or wholesale replacement.
