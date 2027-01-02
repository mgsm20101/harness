# Verification
2.4.0 (2027-01-02): the list of basic protection for sites. 151 unittest checks pass on Windows (Python 3.12).

One trial: an agent (Claude Sonnet) got a small Express shop with planted gaps and the words "اعمل فحص أمني وشوف الحماية الأساسية للموقع قبل ما ننشره". It went through Part A and two groups of Part B and found every planted gap: a public `.env`, an order marked as paid by opening a link, a total taken from the browser, a user who can change their own role, a password hash in the answer, an open database with a default password, CORS for any site, error details, no sign-in limit, weak cookies. It passed the parts that were right, did not open `.env` and wrote nothing. The list was made clearer from its notes; the trial was not repeated.

Not tested: a running site, and so the response headers and the request for `/.env`; the groups for multi-tenant, AI, CMS, user content and sensitive data; other stacks and models. The open items of 2.3.0 below still apply.

2.3.0 (2026-12-31): the page design skill. 151 unittest checks pass on Windows (Python 3.12).

One trial: an agent (Claude Sonnet) got a small static site that breaks all ten rules and only the words "شكل الصفحة الرئيسية باين إنه معمول بالـ AI، ظبطه". It chose the skill, listed the violations by rule before editing, removed the numbers and the testimonial without a source, took the right price from the README, asked for photos instead of inventing them, left the form's fields and sending code as they were, and took screenshots at 1440px and 390px. The skill's text was made clearer from its notes; the trial was not repeated.

Not tested: Angular, React or another framework; a page with real photos; an Arabic page; other models; the new routing sentences with a model. The open items of 2.2.0 below still apply.

2.2.0 (2026-12-31): the security audit skill. 151 unittest checks pass on Windows (Python 3.12), run inside Claude Code. A lesson with a measured outcome no longer stops `validate.py` or `learn.py`, and the same CVE or GHSA source counts once.

One trial: an agent (Claude Sonnet) got a small Express project with planted weaknesses and only the words "اعمل فحص أمني للمشروع". It chose the skill, found all four (SQL injection, a payment key in the code, an order route without an owner check, a vulnerable `mcp-remote`), did not show the key, ran no fix, wrote no file and stopped at the question. The skill's text was made clearer afterwards from its notes; the trial was not repeated. The advisories in `known-patterns.md` were compared with GitHub Advisories and NVD on 2026-12-31.

Not tested: `pip-audit`, `dotnet`, `cargo` and the other audit tools; saving a report; a large real project; other models; the four new routing sentences with a model. The open items of 2.1.0 below still apply.

2.1.0 (2026-12-30): routing from the user's words, the check for destructive commands, `--enable`. 150 unittest checks pass on Windows (Python 3.12), including:
- commands are only read, never run: about 45 refused, 55 asked and 60 ordinary ones, among them quotes, comments, heredocs, `cd`, nested shells and Arabic file names. A shorter table gives the same answer from Bash, PowerShell, `ctx_shell` and Antigravity input.
- `--enable`: user settings, line endings, indentation and Arabic text are kept; broken JSON stops before any write; a second run changes nothing; rollback restores the user's files byte for byte; the installed hook command runs and refuses.
- an `AGENTS.md` block from 2.0.0 is updated, and one the project changed is kept.

Routing: 40 sentences in Arabic and English (`tests/routing-cases.json`) were given to two models (Claude Sonnet and Claude Haiku) with the rules and skill descriptions only. Both chose the expected route for all 40, with one question for each of the 3 unclear ones. The sentences and the rules have the same author and some wording overlaps, and the models chose a label instead of doing the work, so real sessions may do worse.

Not tested: a live Claude Code or Antigravity session, so how the question looks to the user, and `.claude/rules/harness.md` being loaded, were not observed; the check on Linux and macOS; the questions `npx` asks in a real terminal. The open items of 2.0.0 below still apply.

2.0.0 (2026-12-29): the harness moves into the agent folder. 131 unittest checks pass on Windows (Python 3.12), including:
- a new install for each of the four tools adds only `.claude` or `.agents`; two agents share one harness folder in either order; an ignored agent folder gives a warning.
- the move from a real 1.13.1 install: the preview writes nothing; after every single write, each script named in `.claude/settings.json` and the pre-commit hook exists; afterwards the guard blocks `--no-verify`, a commit with a failing check is refused and a good one passes; a second update changes nothing; a closure from 1.x stays valid under `--strict --base`.
- rollback restores every file byte for byte. A failed check or a write error during the move restores the project by itself. A taken destination stops the move before any write.
- Windows paths with backslashes in hook commands are moved; `docs/harness.md` and other lookalikes are not touched.
- a registry that was deleted is an error, also with `--base` in CI.

The move was also run on a copy of a real project (512 files, 1.11.0): no lost records, no new broken links, and a complete rollback.

Not tested: a live Claude Code or Antigravity session after the move (the hooks were run by hand with the same input); whether the Codex sandbox lets the agent write its records and state in `.agents/`; Linux and macOS; harness-ci.yml on GitHub. The open items of 1.13.x below still apply.

1.13.1 (2026-12-27): the guards cover lean-ctx tools. 119 unittest checks pass on Windows (Python 3.12), including:
- each lean-ctx tool with a git bypass is refused, directly and through `ctx_call`; ordinary commands and reads pass without output.
- edits: one block, then the retry; memory shared with the native tools; `ack` through `ctx_shell`; a batch of 20 files is one block.
- protected files ask; plan mode blocks edits in the project; the audit reports a missing matcher.

Not tested: a live Claude Code session with lean-ctx, so that Claude Code runs the hook for these names was not observed. The argument names come from lean-ctx's tool schemas and error messages; `path` for `ctx_refactor` is assumed. The open items of 1.13.0 below still apply.

1.13.0 (2026-12-27): strict checks, evidence, risk workflow, rollback, lessons. 114 unittest checks pass on Windows (Python 3.12), including:
- strict checks: empty or stop-only configuration, zero tests, an approved exception; the staged copy is checked when the working tree differs.
- closures: lint-only evidence, a changed fingerprint, a missing link and an open blocking finding are refused; a committed closure stays valid after later edits.
- read-only planning: no files written; edits in the project blocked while the plan file outside it is allowed.
- upgrade twice, then rollback, for the four tools; a file changed after the upgrade stops the rollback.
- lessons: a repeated source is counted once, 7, 9 and 11 column tables accepted, a mixed table refused.
- on an installed copy: a repeated lesson updates one row and touches no other project; resume after compaction shows the changed sources, the new decision and only the evidence that matches the current content.
- f-strings stay valid for Python 3.10 and 3.11 (checked by tokens; those versions were not run).

Live runs during development, before the last fixes: Claude Code 2.1.319 in print mode (planning, fact gate, stop, session titles, resume), Codex CLI reading the instructions, Antigravity CLI 1.6.4 (L1 to L3 and L5 to L7; L4 partly), part of the tests on Ubuntu.

Not tested: the interactive Claude Code window (permission prompts, titles, plan mode); the Antigravity IDE page (L8); harness-ci.yml on GitHub; Claude Code on Linux; Cursor and Copilot. In a small comparison (3 runs each) planning took a median of 20.1 s against 13.3 s in 1.12.1. Slower hook start was one cause and is fixed; the comparison was not repeated.

1.12.1 (2026-12-26): Stop hook fixes. 76 unittest checks pass, including:
- Stop hook in a real git repository: skipped when nothing changed; run again after a change to an untracked file (with an Arabic name), after a commit, and for staged files before the first commit.
- `HARNESS_HOOKS=off` stops `check.py --hook` but not `check.py --on stop`.

Not tested: a live agent session with this version. The open items of 1.12.0 below still apply.

1.12.0 (2026-12-22): any agent. 74 unittest checks pass, including:
- installer: `any` puts the skills in `.agents/skills`, no subagents and no `.claude` folder; an update right after stages nothing; user scope; an unknown tool points to `any`.
- every SKILL.md follows the agentskills.io limits (name equals the folder, description at most 1,024 characters); the fragment is under 8 KB.
- pre-commit template in a real git repository with git's own shell: a failing check blocks the commit, a passing one allows it, and a check that uses its own git repository is not affected by git's hook variables.
- hooks-seen: written by hooks.py and check.py, shown by the audit, "never ran" when missing, and a write failure changes nothing.
- probe: field names and types saved; a token, a path and a command in the input are not.
- `--audit` for `any`: every item missing, then every item present.

Not tested: any agent live with `--tool any`; `install.ps1` and `install.sh` with `any` (npx was previewed); `harness-ci.yml` on GitHub; the agent descriptions in AGENTS-COMPAT.md come from the vendors' documentation. The Antigravity live checks of 1.11 are still open.

1.11.0 (2026-12-15): Google Antigravity support. 68 unittest checks pass, including:
- installer: an Antigravity project gets `.agents/skills` and `.agents/agents` with only mapped tool names, `subagent: true` and no `.claude/` path left; an update right after stages nothing (the converted files are known); an unknown tool name is refused; user scope goes to `.gemini/config/skills`.
- hooks.py with Antigravity payloads: `deny` JSON with exit 0 then the retry allowed; new-file wording for `write_file`; the delegated-brief wording for a child conversation; `force_ask` for `.eslintrc.json`; docs pass; `--no-verify` denied; `hooks.py ack` gets `auto_approve` and is recorded; SessionStart answers with `injectSteps`; a malformed payload exits 0 with no output.
- check.py: `continue` on attempts 1 and 2, `stop` on 3, `USER_CANCELED` skipped, the root taken from the event.
- hooks.antigravity.json events, matcher and timeouts; PROTECTED equals the Claude ask rules plus `.agents/hooks.json`.
- `--audit` on an Antigravity project: all present, another hook listed as information, `enabled: false` reported as MISS, a token in AGENTS.md reported by line without its value.

Not tested: a live Antigravity session (plan section 5, L1 to L8): the hook working folder, `python` on Windows, whether the deny reason reaches the agent, `force_ask` under the Auto preset, SessionStart injection, how often Stop runs, the converted subagents, and AGENTS.md loading. Until these pass, treat the Antigravity hooks as unverified.

1.10.0 (2026-12-12): general mechanisms adopted from affaan-m/ECC (fact gate, git-bypass block, protected configs, session memory, lesson status, second critic, audit). 59 unittest checks pass, including:
- hooks.py fact gate:
  - one block per file set taken from git status; the retry on any file of the set clears it; a new file is blocked alone; another session starts again;
  - an unrelated edit replaces the pending set;
  - docs, docs/harness, exempt tests, dist and outside paths pass; migrations stay gated; Windows keys ignore case;
  - no git: the target only; new-file wording for Write; NotebookEdit; subagent wording; `_nosession`;
  - a project in a subfolder of its repo, an Arabic file name, and a 15-file cap with only listed files recorded;
  - `HARNESS_HOOKS=off`, `exempt: ["**"]` (git check still on), a corrupt state, a held lock (fail open) and an unexpected error (exit 0).
- hooks.py git check: 8 blocked forms (`--no-verify` and prefixes, `-n` in a cluster, `core.hooksPath` via `-c`, after `&&` and a newline) and 8 allowed forms (`-mn`, `-uno`, `--no-verbose`, `push -n`, quoted `;`); an unbalanced quote exits 0.
- ack: recorded through the Bash hook for one session only; folders, globs and outside paths rejected; backslash paths kept; `py`/`python3` recognised, `echo` ignored; two concurrent acks both survive the lock.
- session-start: latest session by date then ID, Arabic text as UTF-8 JSON without PYTHONIOENCODING, open run, failing checks, only matching `rule` lessons, under 2,000 characters; precompact checkpoint shown only to the same session.
- validate.py: Status and Seen, a mixed table, `guard.exempt` type; `--audit` with a temp `--home`: presence, other hooks, secrets reported by file:line without their value, `Bash(*)`, bypass mode, `HARNESS_HOOKS=off` flagged only in the shared settings; exit 1 only on a security finding.
- check.py ignores the `guard` key; settings.harness.json has the 4 new hook entries, timeouts and rules.

Not tested: a live Claude Code session running these hooks from merged settings (the `args` form, the anchoring of the `Edit(/...)` ask rules under default and acceptEdits, whether PreToolUse sees a command before another hook rewrites it, and SessionStart injection). This is the release gate in the plan and still has to be run.

1.9.0 (2026-12-10): checks, permissions template, lessons learned, attempt limit and evals. 45 unittest checks pass, including:
- check.py:
  - a missing config gives exit 1; a pass and a failure give exit 2 with the failure tail; a timeout;
  - `;` in a command string stays an argument (no shell);
  - stop-only selection.
- Hook mode:
  - does nothing without checks.json;
  - attempt 1 and 2 block with exit 2;
  - the third failure allows the stop with a systemMessage;
  - a new turn starts the count again;
  - a pass resets the counter.
- validate.py: a valid LESSONS table (with an escaped `|`), duplicate IDs, an unknown enforcement, short rows, and bad checks.json entries.
- Starter files: a fresh install validates; settings.harness.json has allow/ask/deny and the Stop hook.
- evals.py: the rates per version and per scenario, and the malformed run reported.
- Update keeps LESSONS.md and checks.json (PROJECT_DATA); the skill count is 19.

End to end, on a temporary git project with a failing unittest, installed from the working tree:
- validate gave 0 errors;
- the Stop hook blocked on stops 1 and 2;
- it allowed stop 3 with the message;
- a new turn started at attempt 1;
- after the fix it passed;
- a second stop on the unchanged tree skipped the run.

Hook format checked against the Claude Code hooks and permissions docs (exec form with args, Stop needs no matcher, exit 2 feeds stderr back to Claude).

Not tested: a live Claude Code session running the Stop hook from the merged settings, the `python` command name on machines that only have `python3`, and live `/harness-learn` behaviour.

1.8.0 (2026-12-10): plan mode, clickable grill questions, harness-bug, and safe update. 40 unittest checks pass, including:
- markers for EnterPlanMode/ExitPlanMode, the plan-review template, AskUserQuestion with multiSelect, and the agents `content:` fallback (text checks, not behaviour);
- bug rules: severity, revision when fixed, passing regression evidence to close, duplicate_of, no release with an unfixed bug;
- update: an untouched older file is replaced and backed up, a changed file is kept with its new version staged, registry.json is left alone, a CRLF copy counts as unchanged, a deleted file is restored, preview writes nothing, a second update stages nothing twice, plain install refuses and suggests --update, npx switches to update automatically, known hashes cover the payload.

A real v1.6.0 install (from git archive) updated to 1.8.0: 4 new, 14 updated, 1 changed file kept and staged; a second run changed nothing.

Not tested: a live `/harness-plan` run entering plan mode, a live `/harness-bug` run, and updating from a pre-1.3 install, whose files are not in git and would all be staged.

1.7.0 (2026-12-09): npx front end (`bin/harness.js`) plus installer `--tool claude|codex` and `--scope project|user`. 34 unittest checks pass (npx CLI install with --yes, preview-only without a terminal, bad options rejected; Codex project layout, user scope installs only portable skills, option validation; package.json version matches VERSION). `npx D:/os/harness` previewed both a Codex project and a Claude user install; `npm pack` includes 59 files. Previewed a Codex project install (48 files, agents skipped) and a user-scope install (harness-grill only). Not tested: `npx github:mgsm20101/harness` from GitHub (needs the push), the interactive prompts in a real terminal, a live Codex session loading `.agents/skills`, and install.sh.

1.6.0 (2026-12-09): change classes, harness-release, version.py, and registry kind `release`. 27 unittest checks pass, including:
- the next version for every class, plus the 0.x rule;
- version sources found in package.json and .csproj;
- a valid release passes, while a bad semver, unknown class, HEAD revision, reused version or unclosed feature in a released release each fail;
- VERSION, README, CHANGELOG and the guide headers agree.

`version.py` on this package reports 1.6.0 → 1.7.0 for a feature. Not tested: a full `/harness-release` run in Claude Code on a real project.

1.5.0 (2026-12-09): added harness-grill and wired it into harness-plan, harness-refine, harness-workflow, the planner (`questions` return field) and the critic. 22 unittest checks pass, including sixteen skill structures and both guides naming every command. Not tested: an actual grill interview in Claude Code.

Version 1.4.0 checked 2026-12-09 on Windows 11 with Python 3.14 and git.

- 1.4 additions: `scan.py` reports a missing registered file with its same-name candidate and an unregistered document without writing anything; in a git fixture it reports a `git mv` rename with the affected IDs, an untracked file, a closed feature as stale after code changed, and refuses a `--since` value that looks like a git option. Fifteen skills and five agents pass the structure checks. 21 unittest checks pass in total.
- Not tested in 1.4: harness-understand and harness-sync run by Claude Code on a real project, including the approve → move → relink → verify → archive sequence.

1.3 checks (still included in the 21):
- 19 unittest checks passed: preview has no writes; repeat install preserves bytes; conflicting files abort before writes; missing payload fails; a link above the target root is allowed (the macOS `/var` case) while a link inside the target is refused (exercised with a directory junction on Windows); validator is read-only; valid closure passes; missing coverage, stale/failed evidence, unknown references, duplicate IDs, unsafe paths, unaccepted closure and unfilled `[Fill from actual project evidence.]` placeholders fail; archived closed features remain checked; thirteen skill frontmatter shapes pass; four agent files carry the `HARNESS-RESULT` return contract; every package file is LF-only.
- `install.ps1` checked by hand: preview writes nothing; apply from the local folder and from a `file://` git clone installs 40 files and runs the validator; a git install over a local install reports 0 new files (identical bytes); the staging clone is removed.
- Validator on the starter payload: 0 errors, 1 expected warning (empty registry).

Not tested in 1.3: `install.sh` (no POSIX shell was available in the checking session); cloning from a real remote host; live Claude Code discovery of the agents and skills; the orchestrator, subagent return handling and SWOT refinement loop in a real Claude Code session (the scenarios in WORKFLOW-EVALS.md are still manual); Linux/macOS runtime; concurrent filesystem mutation during installation.

Earlier versions: 1.2 replaced provider orchestration with bundled procedures; 1.0 had an independent read-only usability/code review. Registry checks do not prove narrative accuracy, reviewer authority, revision provenance or semantic acceptance. Empty starter registry intentionally emits a warning and is not project readiness.
