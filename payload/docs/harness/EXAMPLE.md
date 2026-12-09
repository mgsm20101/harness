# Worked example — synthetic, not project evidence

Suppose an existing export feature has `specs/042-export/spec.md`, `plan.md` and `tasks.md`. Keep those files. Register FEAT-042 against spec.md, REQ-042 against the same file and TASK-042 against tasks.md. Sections in those documents identify the exact requirement and task. A shared file path is permitted; IDs remain distinct.

1. `/harness-feature`: register scope and acceptance: “export includes the requested date range and excludes other dates.” Begin with feature active, requirement active and task todo. Set revision to the actual source revision you intend to verify; update it when the code changes.
2. Use the bundled `/harness-implement` to build the export with red/green tests, then `/harness-review` for the acceptance and engineering review. Optional existing project skills may complement them but are not required.
3. `/harness-evidence`: after running the actual integration check, create `docs/evidence/EVD-042.md` with timestamp, working directory, exact procedure, output, revision and limitations. If the check failed, record fail and keep the feature open.
4. `/harness-close`: assess the observed evidence and reviewer acceptance; create `docs/closures/CLOSE-042.md`. Only then use the closed-state shape below.
5. `/harness-handover`: record what remains, including whether deployment occurred. Closure is not proof of deployment.

Example registry fragment (illustrative revision and paths; do not import as actual proof):

```json
{
  "schema_version": 1,
  "artifacts": [
    {"id":"FEAT-042","kind":"feature","path":"specs/042-export/spec.md","status":"closed","owner":"Example team","updated":"2026-12-08","revision":"example-commit-abc123","links":["REQ-042","TASK-042","EVD-042","CLOSE-042"]},
    {"id":"REQ-042","kind":"requirement","path":"specs/042-export/spec.md","status":"satisfied","owner":"Example team","updated":"2026-12-08","links":["TASK-042","EVD-042"]},
    {"id":"TASK-042","kind":"task","path":"specs/042-export/tasks.md","status":"done","owner":"Example team","updated":"2026-12-08","links":["REQ-042"]},
    {"id":"EVD-042","kind":"evidence","path":"docs/evidence/EVD-042.md","status":"recorded","owner":"Example reviewer","updated":"2026-12-08","revision":"example-commit-abc123","result":"pass","links":["FEAT-042","REQ-042"]},
    {"id":"CLOSE-042","kind":"closure","path":"docs/closures/CLOSE-042.md","status":"accepted","owner":"Example approver","updated":"2026-12-08","revision":"example-commit-abc123","decision":"accepted","links":["FEAT-042","EVD-042"]}
  ]
}
```

For an accepted ADR, link its ID from the feature. For later replacement, retain the old ADR and add `superseded_by` to its registry record. For a new implementation revision, preserve EVD-042/CLOSE-042, reopen FEAT-042, and create fresh evidence and closure IDs.

For logical archival, set `lifecycle` to `archived` and preserve the terminal feature/ADR/evidence status. List these records in historical status sections without moving their files. No record disappears because a milestone ended.
