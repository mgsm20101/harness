---
name: harness-review
description: "Use when reviewing an implementation against its requirements and checking code or test quality before standalone feature closure."
---

# harness-review

Read `docs/harness/POLICY.md` and the relevant existing project instructions first.

Read the canonical requirements, plan, actual diff, affected code and observed tests. Review in two passes:

1. Acceptance: every in-scope requirement is implemented and demonstrated; no unexplained scope changes, missing error paths, unverified assumptions or stale evidence.
2. Engineering: correctness, boundaries, security, data integrity, performance where relevant, maintainability, rollback implications and meaningful tests. Use project-specific rules and available domain documentation. Do not invent findings from generic checklists.
3. Silent failures: empty catch blocks, swallowed errors, fallbacks that hide a failure, lost stack traces or error causes, and I/O without a timeout or rollback. Each one found is a finding with its location.

Report concrete findings with severity, file/location, evidence, impact and suggested correction. Distinguish confirmed defects from questions. Track each disposition: fixed with evidence, accepted risk with actual authority, or unresolved. Critical correctness/security gaps block closure. Reverify affected behavior after fixes and capture evidence at the final revision.

For a `major` change, after the first review is ready, run one confirmation review with a second, fresh reviewer (its findings use the prefix `B-`); a critical or high B finding returns the work to implementation. Use an independent reviewer only when available and authorized; otherwise perform a separate review pass and label it self-review. Never imply independence that did not occur. A review is not a test run; record both separately. Use the bundled review template, register it as a document and link the feature. Provide the result and open findings to harness-close. Check the diff against the rules in `docs/harness/LESSONS.md` whose scope matches. When a finding is a mistake likely to repeat, or breaks an existing lesson, suggest `/harness-learn`.

Preserve unrelated content. Record actual evidence and remaining gaps. No automatic deletion, installation, commits, publishing or wholesale replacement.
