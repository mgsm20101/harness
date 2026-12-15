# Eval run
Save as `docs/harness/evals/EVAL-YYYYMMDD-NN.md`. One file per scenario run. `tools/harness/evals.py` reads the fields below.

- harness: 1.11.0
- model: [model name]
- tool: claude
- scenario: [exact scenario name from WORKFLOW-EVALS.md]
- result: pass
- date: YYYY-MM-DD

## What happened
[What the agent did, step by step, with the paths and commands it used.]

## Compared to expected
[Which expected observations held and which did not. For a fail or partial, say whether the cause was the model or the harness: missing context, a missing tool, an unclear error message or an unclear rule.]

## Follow-up
[A lesson (/harness-learn), a skill change, or none.]
