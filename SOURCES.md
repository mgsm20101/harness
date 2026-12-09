# References and design boundaries
Reviewed 2026-12-08. Upstream main branches and documentation can change; this package does not pin or install them.

- [Claude Code skills](https://code.claude.com/docs/en/skills): project skills under `.claude/skills/`, YAML name/description and SKILL.md entrypoints.
- [GitHub Spec Kit](https://github.com/github/spec-kit): specification → plan → tasks separation. This starter adds a cross-artifact registry; it does not implement or rename Spec Kit commands.
- [Spec persistence](https://github.com/github/spec-kit/blob/main/docs/concepts/spec-persistence.md): teams choose document retention. This starter chooses retained records and logical archival.
- [Superpowers](https://github.com/obra/superpowers): focused workflows and verification before completion. This starter adds evidence records and resumable governance; it does not copy its skills or enforce its development workflow.

All bundled prose and scripts are original for this starter. No upstream source files are redistributed. Existing user/project skills and full prior conversation artifacts were unavailable; integration guidance is a mapping procedure, not an audit or migration result.
