---
name: harness-doctor
description: "Use when diagnosing Harness setup, skill scope conflicts, project checks or hook readiness without changing configuration."
---

# harness-doctor

Run `python .claude/harness/tools/validate.py --root . --audit` for the current project. Use `--json` for a structured report. Explain which skill scopes overlap, which hooks are configured, which runtime events were observed, and which remain unknown. A timestamp confirms invocation only. A configured hook or installed plugin does not prove it is enabled or active.

Show any overlap between personal setup, project planning skills and plugin workflows. Ask the user to choose one owner per stage when instructions disagree. Keep the diagnostic read-only. Never install, enable, merge, move or disable settings as part of this command.
