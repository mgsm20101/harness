# Claude Code Project Harness Starter
Version 2.4.0 • 2027-01-02 • Python 3.10+ • No third-party Python packages.

Reusable project/document governance, not an application framework. Original starter inspired by Spec Kit and Superpowers; neither is bundled or required. Existing project skills were not supplied and have NOT been audited. No claim of live Claude Code execution is made.

**User guide / دليل الاستخدام:** [English](payload/.claude/harness/GUIDE.en.md) • [العربية](payload/.claude/harness/GUIDE.ar.md). Both are installed into every project as `.claude/harness/GUIDE.en.md` and `.claude/harness/GUIDE.ar.md`.

## Install with npx (Node 18+, Python 3.10+, git)
Run it inside your project. It asks which tool (Claude Code, Codex, Antigravity or any other agent) and where: this project (the full harness) or the tool for every project (the portable skills). It then previews, and installs after you confirm.
```powershell
npx github:mgsm20101/harness#v2.4.0
```
It also asks whether to turn on the rules and the guards now (`--enable rules,hooks`): your own content in those files stays.

Without questions: `--tool claude|codex|antigravity|any`, `--scope project|user`, `--target DIR`, `--enable rules,hooks`, `--yes` (install without asking), `--dry-run` (preview only). Without a terminal and without `--yes`, it only previews.
```powershell
npx github:mgsm20101/harness#v2.4.0 --tool claude --scope user --yes
```

## Fast install (git or local folder)
`install.ps1` (Windows PowerShell) and `install.sh` (POSIX sh) wrap the installer. A git source is shallow-cloned into a temporary staging folder that is removed afterwards; a local folder is used as is. Without `-Apply`/`--apply` they only preview. After applying they run the validator.

```powershell
.\install.ps1 -Target D:\work\my-app
```
```powershell
.\install.ps1 -Target D:\work\my-app -Apply
```
```powershell
.\install.ps1 -Target D:\work\my-app -Source https://github.com/mgsm20101/harness.git -Ref v2.4.0 -Apply
```
```sh
./install.sh --target ~/work/my-app --source https://github.com/mgsm20101/harness.git --ref v2.4.0 --apply
```

`-Tool claude|codex|antigravity|any` picks the skills folder: `.claude/skills` for Claude, or `.agents/skills` for Codex and `any` (no subagents) and Antigravity (subagents converted into `.agents/agents`). `-Scope user` installs only the portable skills (today `harness-grill`) into `~/.claude/skills` or `~/.agents/skills`, with no `-Target`. The sh wrapper uses `--tool` and `--scope`.

`-Source` defaults to the folder holding the script. Git sources need `git`; `-Ref` pins a branch or tag. Package files are LF-only (`.gitattributes`), so git and local installs produce identical bytes. The same no-overwrite rule applies: an already-installed older version conflicts and aborts; merge updates manually.

## Quick start (manual)
Extract this ZIP into a separate staging directory, NOT over your repository.
From that extracted directory:

```sh
python tools/install.py --target "/absolute/path/to/project"
python tools/install.py --target "/absolute/path/to/project" --apply
python "/absolute/path/to/project/.claude/harness/tools/validate.py" --root "/absolute/path/to/project"
```

On Windows use `py -3` instead of `python` if needed. The first command previews. The second creates missing files only. Any differing destination file aborts the entire preflight; identical files are skipped. There is no overwrite flag, deletion, Git operation, package installation, hook, or network operation. Installation is not transactional against concurrent writers: do not edit the destination while installing. On an I/O failure, inspect the printed created paths and rerun; existing files remain intact.

Turn on the rules and the guards with `--enable rules,hooks` (both are off without it). Rules go to `.claude/rules/harness.md` for Claude Code, or a marked block in `AGENTS.md` for other agents. Hooks are merged into `.claude/settings.json` or `.agents/hooks.json`. The preview lists these files, everything already in them stays, and `--rollback` undoes it. The installer never writes `CLAUDE.md`.

Open your agent at the project root and say what you want in your own words; it picks the skill. To choose one yourself, use `/harness-workflow` for the standalone feature/bug lifecycle (see `.claude/harness/WORKFLOW.md`), or `/harness-start`, then `/harness-feature` for a feature; `/harness-status` for status; `/harness-adr` for a decision; `/harness-evidence` to record verification; `/harness-close` to assess closure; `/harness-lifecycle` to organize artifacts; `/harness-handover` before changing sessions. If commands do not appear, check `.claude/skills/<name>/SKILL.md` (`.agents/skills/` for other agents), restart the session and inspect any skill-name collisions in other scopes.

## Package map
- `payload/.claude/skills/`: twenty-two project-scoped skills.
- `payload/.claude/agents/`: five stage subagents (explorer, planner, critic, implementer, reviewer) with a fixed `HARNESS-RESULT` return block.
- `install.ps1`, `install.sh`: fast install from git or a local folder.
- `payload/.claude/harness/`: policy, templates, integration guide and examples.
- `payload/.claude/harness/tools/validate.py`: read-only structural and closure checks; `--audit` checks the harness setup and settings security.
- `payload/.claude/harness/tools/hooks.py`: Claude Code hooks (fact gate, git hook-bypass block, session memory, compaction checkpoint). `danger.py`, next to it, decides which commands are refused or asked about.
- `payload/.claude/harness/tools/scan.py`: read-only drift report (missing, unregistered, changed, stale).
- `payload/.claude/harness/tools/version.py`: read-only version finder and next-version calculator.
- `VERSION`, `CHANGELOG.md`: this package's own version and history.
- `tools/install.py`: dry-run-first additive installer. `tools/migrate.py`: the move from the 1.x layout. `tools/enable.py`: turning on the rules and hooks.
- `tests/test_harness.py`: isolated regression checks; run `python -m unittest discover -s tests -v`.
- `SOURCES.md`: reference URLs and adaptation boundaries.
- `VERIFICATION.md`: actual package checks and limitations.

## الاستخدام بالعربية
فك الضغط في مجلد منفصل، ثم نفّذ المعاينة قبل التثبيت. سجّل المستندات الحالية بمساراتها الأصلية بدل نسخها. ابدأ بـ `/harness-start` لتحديد حالة المشروع والملفات المتاحة، ثم استخدم مهارة المهمة المطلوبة. حالة `closed` تحتاج أدلة مرتبطة بالنسخة التي تم اختبارها؛ اجتياز فحص الحزمة لا يعني نجاح اختبارات التطبيق.

## Updates and removal
Update an existing install with the same npx command (it detects the install), or with `-Update` / `--update`. It always previews first.
- Files that match any released harness version (`tools/known_hashes.json`) are replaced, and a backup goes to `.claude/harness/.state/updates/<stamp>/backup/`.
- Files the project changed are kept, and their new version is staged in `.claude/harness/.state/updates/<stamp>/new/`.
- `checks.json` and everything in `docs/` are project data and are never replaced.
- A 1.x project is moved to the 2.x layout in the same step, with a preview, a check afterwards and `--rollback`.
- Line endings are ignored when comparing, so an old CRLF checkout still counts as untouched.

There is no force mode. Back up or commit your own work according to project policy before manual changes. Keep customized files. Removal is manual and limited to files you have inspected; never delete governed project records merely to uninstall skills. No automatic cleanup or archive moves.

## Version 2.4: basic protection for a site
The security audit now also checks what a site should have even when no vulnerability is known: 50 rules for every site (an unreachable `.env`, password storage, cookies, HTTPS, security headers, backups and more) and 32 rules by type of project. They come from OWASP, NIST, MDN and others; the sources are in the list.

النسخة 2.4: الفحص الأمني بقى يراجع كمان الحماية الأساسية للموقع: 50 قاعدة لأي موقع و32 قاعدة حسب نوعه، ومكتوب معاها المراجع.

## Version 2.3: page design
`/harness-ui`, or just "make this page look better", checks a page against ten rules that stop it looking generated, fixes what breaks them, and shows desktop and phone screenshots. It asks for your real text, photos and numbers instead of inventing them.

النسخة 2.3: قول "حسّن شكل الصفحة" والهارنس يطلّع اللي بيخالف عشر قواعد تصميم، ويصلّحه بالترتيب، ويوريك صورة كمبيوتر وصورة موبايل. الكلام والصور والأرقام الحقيقية بيسألك عليها ومابيخترعهاش.

## Version 2.2: security audit
`/harness-security`, or just "run a security audit", checks the installed versions against live advisories, then secrets, settings, code and business logic. Each finding needs evidence. It only reads, and asks before it saves anything.

النسخة 2.2: قول "اعمل فحص أمني" والهارنس يفحص المكتبات والأسرار والإعدادات والكود، ومع كل ملاحظة دليل. قراءة بس، وبيسألك قبل ما يحفظ أي حاجة.

## Version 2.1: say what you want, without losing work
- **No skill names needed.** The agent works out from your words whether you want a feature, a staged system, a task for later, a bug fix, a small edit, progress or just an answer. If two meanings lead to different work it asks one question.
- **Destructive commands.** Deleting a drive, the home or project folder or `.git`, a force push and `DROP DATABASE` are refused. Deleting a folder, `git reset --hard`, `git clean`, dropping tables and similar ask you first and show what would be lost. Ordinary work, such as deleting `node_modules`, is not interrupted.
- **Turned on by the installer**, with your approval: `--enable rules,hooks`.

النسخة 2.1: قول اللي عايزه بكلامك والـ agent يختار المهارة. الأوامر المدمرة إما ممنوعة أو بيسألك قبلها ويوريك هتخسر إيه. والتفعيل بقى من المثبّت نفسه بعد موافقتك.

## Version 2.0: a clean project folder
- A new install adds only the agent folder. The harness is in `.claude/harness/` (Claude Code) or `.agents/harness/` (other agents), one per project even with two agents.
- `docs/` holds your documents: `STATUS.md`, `ROADMAP.md`, `features/<ID>-<name>/` with the spec, plan and tasks, and `bugs/`. Internal records are in `docs/.records/`. Nothing is created before it has content.
- `docs/harness/`, `tools/harness/`, `.harness/` and `.harness-update/` are gone. Updating a 1.x project moves everything and fixes the references.

النسخة 2.0: فولدر المشروع بقى نضيف. الهارنس كله جوه فولدر الـ agent، و `docs/` فيه مستنداتك بس.

## Version 1.12: any agent
- `--tool any` installs for every agent that reads `AGENTS.md` and `.agents/skills/` (Cursor, GitHub Copilot, OpenCode, Windsurf and others). `.claude/harness/AGENTS-COMPAT.md` lists each agent's install option and what to use when it lacks a tool that a skill names.
- Checks that do not depend on the agent: a git pre-commit hook and a GitHub Actions workflow in `.claude/harness/templates/`. `/harness-start` installs them after you approve.
- `validate.py --audit` shows when each hook last ran, so a hook that never fires is visible. `hooks.py probe` records the input format of an agent not supported yet.

النسخة 1.12: الهارنس بيشتغل مع أي agent بـ `--tool any`، ومعاه فحص عند الـ commit وفي الـ CI مهما كان الـ agent.

## Version 1.11: Google Antigravity
- `--tool antigravity` installs the skills into `.agents/skills/` and converts the 5 subagents into `.agents/agents/` (Antigravity tool names, `subagent: true`). User scope goes to `~/.gemini/config/skills`.
- `.claude/harness/hooks.antigravity.json` brings the fact gate, the git-bypass block, session memory and the Stop checks to Antigravity; `/harness-start` merges it into `.agents/hooks.json` after you approve. Protected configs get an approval prompt (`force_ask`).
- `hooks.py` and `check.py` read both payload formats; `validate.py --audit` detects an Antigravity project.
- Not in Antigravity: PreCompact (its own `/compact` keeps state) and the Claude permission rules (use its permission preset).

النسخة 1.11: تقدر تسطّب الهارنس لـ Google Antigravity بـ `--tool antigravity`، والـ hooks بتتدمج في `.agents/hooks.json` من `/harness-start`.

## Version 1.10: guards, session memory, lesson status and audit
General harness mechanisms adapted from [affaan-m/ECC](https://github.com/affaan-m/ECC) (MIT), rewritten in Python stdlib; no ECC code is copied.
- **Fact gate:** the first edit of a code file in a session is blocked once per file set until Claude states who uses it, what public API changes, the data format, and the user's instruction quoted. Tests and build output are exempt (`guard.exempt` in `checks.json`); `hooks.py ack` clears files not changed yet.
- **No git hook bypass:** `--no-verify`, `-n` and `core.hooksPath` overrides are blocked (best-effort parsing, deny rules as a second layer).
- **Protected configs:** ask rules for lint and format configs, `checks.json`, `.claude/settings*.json` and `.claude/harness/tools/**`.
- **Session memory:** a SessionStart hook injects the next action, open run, failing checks and matching lessons; a PreCompact hook writes `.claude/harness/.state/checkpoint.json`.
- **Lessons** gain Status (`hint`, `rule`, `superseded`) and Seen; repeated lessons are promoted after approval.
- **Second critic** for `major` changes, and stall detection for every class.
- **`validate.py --audit`:** harness presence and settings security; exit 1 only for a security finding.
- **Off-switch:** `HARNESS_HOOKS=off` in `.claude/settings.local.json`.

النسخة 1.10: Claude لازم يقول حقائق عن الملف قبل أول تعديل فيه، وممنوع يتخطى الـ git hooks أو يعدّل إعدادات الـ lint من غير ما يسألك. الجلسة الجديدة بتبدأ بملخص آخر جلسة، والدروس بقت ليها حالة، و `validate.py --audit` بيفحص الإعدادات.

## Version 1.9: checks, permissions, lessons learned and evals
The harness now covers the verification, permission and self-improvement layers around the model. Claude Code and Codex already provide the loop, tools, compaction and sandbox.
- `.claude/harness/tools/check.py` runs the project's listed checks.
- A Stop hook template sends failures back to Claude, and stops after 3 attempts.
- Permission rules block destructive commands and secrets.
- `/harness-learn` turns mistakes into rules that later tasks read.
- `.claude/harness/tools/evals.py` tracks the pass rate per version.

## Version 1.8: plan mode, plan review and clickable questions
- `/harness-plan` enters Claude Code plan mode (`EnterPlanMode`). There it grills, plans and runs the SWOT loop read-only, then shows the plan with `ExitPlanMode` in the `templates/plan-review.md` layout. Files are written only after approval. Other tools: their read-only mode if any, else the same approval gate.
- harness-grill asks through `AskUserQuestion`: 2-4 options, recommended first, single or multi select, and "Other" for free answers. Open questions stay as text; tools without a choice UI get numbered options.
- In plan mode the planner and critic return their text in `content:` instead of writing files.

النسخة 1.8: لما تطلب خطة، Claude بيدخل plan mode، ويسألك أسئلة بتختار إجابتها بالضغط (اختيار واحد أو أكتر)، ويعرض عليك الخطة كاملة، ومش بيكتب أي ملف غير بعد موافقتك.

## Version 1.7: install for Claude or Codex, per project or per user
- `-Tool codex` installs the skills into `.agents/skills/`, skips the Claude-only subagents, and tells you to merge the fragment into `AGENTS.md`.
- `-Scope user` installs the portable skills once for every project. Skills that depend on the project files are listed as not installed, never half-installed.

النسخة 1.7: تقدر تسطّب لـ Claude أو لـ Codex، ويا إما جوه مشروع واحد يا إما على مستوى المستخدم لكل المشاريع.

## Version 1.6: change size drives process and version
Every request is classified at start:

| Class | Meaning | Bump |
|---|---|---|
| `major` | breaking change | MAJOR |
| `feature` | new capability | MINOR |
| `small` | fix or small function | PATCH |
| `chore` | nothing shipped changes | none |

The class sets grill depth, SWOT rounds, review depth and the version. `/harness-release` collects the closed work and takes the largest class. It updates every version file and `CHANGELOG.md`, runs the full tests, and asks before commit, tag, push or deploy. Full rules: `payload/.claude/harness/WORKFLOW.md` → Change class.

النسخة 1.6: كل تعديل بيتصنّف: كبير بيكسر التوافق، أو feature جديدة، أو تعديل صغير، أو شغل داخلي. التصنيف بيحدد عمق الأسئلة وعدد لفات SWOT ورقم الإصدار، و `/harness-release` بيطلّع الإصدار ويكتب الـ CHANGELOG.

## Releasing this package
The harness versions itself with its own rules (`VERSION`, `CHANGELOG.md`, this README header):
1. Classify the change set and compute the version: `python payload/.claude/harness/tools/version.py --root . --class <major|feature|small>`.
2. Update `VERSION`, `package.json`, `payload/.claude/harness/HARNESS-VERSION`, the README header, the guide headers and a new `CHANGELOG.md` section.
3. Run `python tools/build_known_hashes.py`, so the next version can update this one.
4. Run `python -m unittest discover -s tests -v`. Tests check that every version line agrees and that the known hashes cover the payload.
5. Commit, then tag with `git tag vX.Y.Z`. Users install that tag with `-Ref vX.Y.Z`.

## Version 1.5: grill before planning
- `/harness-grill` interviews the user before any plan. It asks one question at a time with a recommended answer, asks the why behind every requirement, turns vague words into measurable rules, checks the code before asking, and walks every branch of the decision tree (purpose, users, scope, data, flows, integrations, non-functional, constraints, delivery, acceptance, ownership). The confirmed result is saved as `grill.md`.
- harness-plan, harness-refine and harness-workflow run it first. Subagents never question the user: the planner lists open decisions under `questions` in its HARNESS-RESULT, and the main session asks them. The critic challenges grill assumptions and flags issues that need a user decision.

النسخة 1.5: قبل أي خطة، Claude بيسألك سؤال سؤال ومعاه اقتراحه، وبيسأل "ليه" ورا كل متطلب لحد ما يوصل للسبب الحقيقي، وبيغطي كل فروع المشروع. التخطيط مش بيبدأ غير بعد ما تأكد الملخص.

## Version 1.4: understand and sync
- `/harness-understand` builds or refreshes `docs/.records/PROJECT-MAP.md` from the actual code (stack, folders, entry points, commands, conventions, integrations, unknowns), delegating large areas to the read-only `harness-explorer` subagent.
- `/harness-sync` brings the registry up to date after files change, are added, moved or deleted. It runs `python .claude/harness/tools/scan.py --root . --since <last-sync>`, relinks moved files, registers new documents and reports stale features.
- Moving and removing always follow: plan → approve → move (`git mv`, no overwrite) → relink → verify → remove. Removal is first a move to `docs/.records/archive/<date>/`; permanent deletion needs a separate explicit request.

النسخة 1.4: مهارة `harness-understand` بتفهم المشروع وتكتب خريطة له، ومهارة `harness-sync` بتحدّث ملفات الهارنس لما ملفات تتغير أو تتضاف أو تتنقل. أي ملف في مكان غلط بيتنقل للمكان الصح وتتصلّح الروابط اللي بتشاور عليه الأول، وبعدين بس يتشال (والشيل نفسه نقل للأرشيف، والحذف النهائي بطلب صريح).

## Version 1.3: orchestrator, subagents and SWOT refinement
- The main Claude Code session running `/harness-workflow` is the orchestrator; subagents cannot start subagents, so coordination never moves into one.
- Each stage subagent writes `docs/.records/runs/<RUN-ID>/<stage>-<round>.md` and ends with a `HARNESS-RESULT` block. The orchestrator reads the block, falls back to the file, and marks the stage blocked if both are missing.
- `/harness-refine` loops plan → SWOT critique → revise until no critical/high issue is open, the round limit (default 3) is reached, or the user accepts the remaining risk.

النسخة 1.3: الجلسة الرئيسية هي اللي بتنسّق الشغل، وكل sub-agent لازم يرجّع بلوك `HARNESS-RESULT` ويكتب نفس النتيجة في ملف، فالنتيجة متضيعش. وفيه لوب: خطة ← تقييم SWOT ← مراجعة المشاكل ← تعديل، لحد ما نوصل لصورة نهائية.

## Version 1.2: fully standalone
No Spec Kit or Superpowers installation, discovery, invocation or configuration is required. Their ideas are references only. The bundled harness-plan, harness-implement and harness-review procedures cover requirements, planning, task decomposition, TDD, root-cause diagnosis, review and final verification. harness-workflow coordinates them and persists status.

Use `/harness-workflow` with your request. For planning only use `/harness-plan`; for an authorized task or bug use `/harness-implement`; for review use `/harness-review`. Targeted repairs of existing files are supported, while installation remains non-overwriting. Existing project skills are optional, not dependencies. The agent and the application's own build/test tools are separate runtime requirements; Python 3.10+ supports the installer and document validator.

احتفظنا بأفكار التخطيط والاختبار كمرجع، لكن كل إجراءات العمل أصبحت داخل الحزمة نفسها. لا تحتاج تثبيت الأداتين أو ربطهما.
