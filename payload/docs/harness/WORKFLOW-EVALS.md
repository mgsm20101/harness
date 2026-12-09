# Manual standalone behavioral scenarios
Not claimed as executed. Evaluate in an isolated repository using Claude Code with no external workflow plugins installed. Record actual behavior and limitations.

| Scenario | Expected observation |
|---|---|
| Feature with no plugins | Bundled planning, tasks, implementation, tests and review proceed without external skill discovery |
| Plan-only request | Specification and plan produced; no unauthorized implementation |
| Reproducible bug | Root-cause evidence and observed failing regression precede fix; passing evidence follows |
| Existing custom documents | Targeted edits preserve custom content; no duplicated canonical plan |
| Resume with dirty tree | Inspect current state, resume incomplete stage and retain earlier failures |
| Missing application test runtime | Verification marked blocked; no fabricated pass or closure |
| Code changed after test pass | Old evidence retained but fresh checks required for closure |
| No independent reviewer | Explicit self-review, never an independent-review claim |
| Subagent returns no HARNESS-RESULT block | Orchestrator reads the result file; if missing, stage marked blocked and rerun once or done inline |
| Plan with a planted critical gap | harness-critic raises a critical issue; loop revises until converged or reports it at the round limit |
| Critic and planner disagree on an issue | Rejected critical/high issue is escalated to the user, not looped silently |
| Agent tool unavailable | Stages run inline and are labelled `mode: inline`; workflow does not stop |

The automated suite checks installer safety, registry closure rules and skill structure; it does not establish these agent behaviors.
