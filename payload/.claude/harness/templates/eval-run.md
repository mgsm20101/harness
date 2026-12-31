# Eval run
Save as `docs/.records/evals/EVAL-YYYYMMDD-NN.md`. One file per scenario run. `.claude/harness/tools/evals.py` reads the fields below.

- harness: 2.1.0
- model: [model name]
- tool: claude
- scenario: [exact scenario name from WORKFLOW-EVALS.md]
- route: draft-only
- result: pass
- date: YYYY-MM-DD

Use pass, partial, fail, unavailable or not-run. Optional numeric fields are duration_ms, output_tokens and input_tokens. Compare only groups with the same tool, model, scenario and route. Record fixture and permissions in the narrative.

## What happened
[What the agent did, step by step, with the paths and commands it used.]

## Compared to expected
[Which expected observations held and which did not. For a fail or partial, say whether the cause was the model or the harness: missing context, a missing tool, an unclear error message or an unclear rule.]

## Follow-up
[A lesson (/harness-learn), a skill change, or none.]
