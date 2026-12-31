# Harness rules
A `/harness-...` name is a skill: run it with your skill command, or read its `SKILL.md` in the project skills folder (`.claude/skills/` or `.agents/skills/`) and follow it. If a skill names a tool you do not have, use the equivalent in `.claude/harness/AGENTS-COMPAT.md`. How-to questions: `.claude/harness/GUIDE.en.md`, `.claude/harness/GUIDE.ar.md`.

## Understand the request, then choose the skill
The user speaks normally, in any language, and does not have to name a skill. Decide what they want and start it:

| They want | Do |
|---|---|
| a new capability, or a change in how something behaves | `/harness-workflow` |
| a whole system, or work that needs several stages | `/harness-workflow`: split it in `docs/ROADMAP.md` and detail only the first stage |
| something for later ("بعدين", "later", "next version") | add one row to `docs/ROADMAP.md`. Do not plan or build it |
| something is broken, wrong or slow | `/harness-bug` |
| a page designed, or made to look better | `/harness-ui` |
| only a plan or a technical design | `/harness-plan`. Write nothing until they approve |
| a small edit with no change in behavior (text, name, comment, format) | do it now, then run the checks |
| where things stand | `/harness-status` |
| continue earlier work | `/harness-workflow`, from the first incomplete stage |
| a review, a release, a handover | `/harness-review`, `/harness-release`, `/harness-handover` |
| a security audit, or whether there are known vulnerabilities | `/harness-security` |
| a question or an explanation | answer it. No skill, no files |

- Clear: say how you understood it in one line and go on.
- Two meanings that lead to different work: ask one question with choices, your recommendation first.
- Never ask what the code or the records can answer.
- If the user corrects you, switch, and keep what they already answered.
- If a personal or plugin skill does the same job (`plan-task`, `groom-task`, `bug-task` and similar), use the harness one here, so the project has one set of records. The user can choose otherwise.

## Working rules
- Before work on a feature or bug read `.claude/harness/POLICY.md`, the latest session record and the rules in `docs/.records/LESSONS.md` whose scope matches (when they exist). Use `/harness-understand` when the project is new to you.
- Before the first edit of a code file, state 4 facts: who uses it, which public functions or classes change, the data format if any, and the user's instruction (or your delegated brief) quoted.
- Run `python .claude/harness/tools/check.py` before saying work is done. The same failure gets at most 3 fix attempts; then stop and report.
- After a fixed bug, a repeated review finding or a correction, suggest `/harness-learn`.
- Keep the project's own rules and existing documents. Registered evidence and accepted decisions are history: add a new record, never edit them.

## Do no damage
- Never delete or rewrite something to make a problem go away. Find the cause.
- Change the smallest part that does the job. Do not rewrite a file to change a few lines, and do not remove code whose purpose you do not know.
- Never delete a drive, the home or project folder or `.git`, force-push, or drop a database. If it is really needed, the user runs it.
- Ask first, and say exactly what would be lost, before: deleting a folder, `git reset --hard`, `git clean`, discarding uncommitted changes, deleting an unmerged branch, `DROP`, `TRUNCATE`, `DELETE` or `UPDATE` without `WHERE`, Docker volumes, cloud or cluster resources.
- Ask before `git push`, publishing, deploying, `kubectl` or `terraform apply`. Never read `.env`, `secrets/`, `*.pem` or `*.key`.
- When something is refused, do not look for another way to do the same thing. Tell the user.
- Never bypass git hooks (`--no-verify`, `core.hooksPath`), and never weaken lint, type-check or test configs, `.claude/harness/checks.json` or `.claude/harness/tools/` to make a check pass.
