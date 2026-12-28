---
name: harness-review
description: "Use when reviewing an implementation against its requirements and checking code or test quality before standalone feature closure."
---

# harness-review

Read `.claude/harness/POLICY.md` and the relevant existing project instructions first.

Read the canonical requirements, plan, actual diff, affected code and observed tests. Review each task and repeat on the full change. The final pass includes integration failures and interactions across tasks. Apply the risk workflow in WORKFLOW.md. Use these checks:

1. Acceptance: every in-scope requirement is implemented and demonstrated; no unexplained scope changes, missing error paths, unverified assumptions or stale evidence.
2. Engineering: correctness, boundaries, security, data integrity, performance where relevant, maintainability, rollback implications and meaningful tests. Use project-specific rules and available domain documentation. Do not invent findings from generic checklists.
3. Silent failures: empty catch blocks, swallowed errors, fallbacks that hide a failure, lost stack traces or error causes, and I/O without a timeout or rollback. Each one found is a finding with its location.

Challenge each finding against the requirement, code and observed behavior before editing. Record invalid recommendations as disputed with a rationale and passing counter-evidence at the reviewed revision. Record a change awaiting evidence as fix-pending. Keep unresolved blocking findings visible.

Report concrete findings with severity, file/location, evidence, impact and suggested correction. Distinguish confirmed defects from questions. Track each disposition: fixed with evidence, accepted risk with actual authority, or unresolved. Unresolved critical, high and explicitly blocking findings block closure. Strict review requires an independent reviewer or a human reviewer. If unavailable, mark the stage blocked unless the authorized decision-maker approves and records an exception. Reverify affected behavior after fixes and capture evidence at the final revision.

For a `major` change, after the first review is ready, run one confirmation review with a second, fresh reviewer (its findings use the prefix `B-`); a critical or high B finding returns the work to implementation. Use an independent reviewer only when available and authorized; otherwise perform a separate review pass and label it self-review. Never imply independence that did not occur. A review is not a test run; record both separately. Use the bundled review template, register it as a document and link the feature. Provide the result and open findings to harness-close. Check the diff against the rules in `docs/.records/LESSONS.md` whose scope matches. When a finding is a mistake likely to repeat, or breaks an existing lesson, suggest `/harness-learn`.

Preserve unrelated content. Record actual evidence and remaining gaps. No automatic deletion, installation, commits, publishing or wholesale replacement.
