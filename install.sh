#!/bin/sh
# Quick install of the harness, from a git repository or a local folder.
# Usage: ./install.sh [--target DIR] [--source GIT_URL|DIR] [--ref BRANCH_OR_TAG]
#                     [--tool claude|codex|antigravity|any] [--scope project|user] [--update]
#                     [--enable rules,hooks] [--apply]
# --scope project (default) needs --target. --scope user installs the portable skills
# into ~/.claude/skills (claude), ~/.agents/skills (codex, any) or ~/.gemini/config/skills (antigravity).
# Without --apply it only previews. A plain install never overwrites; any differing file aborts.
# --update updates an existing install: untouched harness files are replaced (backed up), changed ones are kept
# and their new version is staged in <agent folder>/harness/.state/updates/. A 1.x project is moved to the 2.x layout.
# --enable turns on the rules (.claude/rules/harness.md or a block in AGENTS.md) and the hooks; your own content stays.
set -eu

target='' source=$(cd "$(dirname "$0")" && pwd) ref='' apply='' tool=claude scope=project update='' enable=''
while [ $# -gt 0 ]; do
  case "$1" in
    --target) target=$2; shift 2 ;;
    --source) source=$2; shift 2 ;;
    --ref) ref=$2; shift 2 ;;
    --tool) tool=$2; shift 2 ;;
    --scope) scope=$2; shift 2 ;;
    --enable) enable=$2; shift 2 ;;
    --apply) apply=--apply; shift ;;
    --update) update=--update; shift ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done
case "$tool" in claude|codex|antigravity|any) ;; *) echo "--tool must be claude, codex, antigravity or any (for any other agent)" >&2; exit 2 ;; esac
case "$scope" in project|user) ;; *) echo "--scope must be project or user" >&2; exit 2 ;; esac
if [ "$scope" = project ] && [ -z "$target" ]; then
  echo 'Usage: install.sh --target DIR [--source GIT_URL|DIR] [--ref REF] [--tool claude|codex|antigravity|any] [--apply]  (or --scope user)' >&2; exit 2
fi

if command -v python3 >/dev/null 2>&1; then py=python3
elif command -v python >/dev/null 2>&1; then py=python
else echo 'Python 3.10+ not found.' >&2; exit 1; fi

staging=''
cleanup() { if [ -n "$staging" ]; then rm -rf -- "$staging"; fi; }
trap cleanup EXIT

case "$source" in
  http://*|https://*|ssh://*|file://*|git@*|*.git)
    command -v git >/dev/null 2>&1 || { echo 'git is required for a git source.' >&2; exit 1; }
    staging=$(mktemp -d)
    if [ -n "$ref" ]; then git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$ref" -- "$source" "$staging/pkg"
    else git clone --quiet --depth 1 -- "$source" "$staging/pkg"; fi
    root="$staging/pkg" ;;
  *) root=$source ;;
esac

[ -f "$root/tools/install.py" ] && [ -d "$root/payload" ] || { echo "Not a harness package: $root" >&2; exit 1; }

set -- --tool "$tool" --scope "$scope"
if [ -n "$target" ]; then set -- "$@" --target "$target"; fi
if [ -n "$apply" ]; then set -- "$@" --apply; fi
if [ -n "$update" ]; then set -- "$@" --update; fi
if [ -n "$enable" ]; then set -- "$@" --enable "$enable"; fi
"$py" "$root/tools/install.py" "$@"
if [ -z "$apply" ]; then
  echo 'Preview only. Rerun with --apply to install.'
elif [ "$scope" = user ]; then
  echo "Next: restart $tool so it loads the new skills."
else
  engine=.claude/harness
  [ -f "$target/$engine/HARNESS-VERSION" ] || engine=.agents/harness
  "$py" -B "$target/$engine/tools/validate.py" --root "$target"
  instructions=AGENTS.md
  if [ "$tool" = claude ]; then instructions=CLAUDE.md; fi
  case "$tool" in
    codex) app=Codex ;;
    antigravity) app=Antigravity ;;
    any) app='your agent' ;;
    *) app='Claude Code' ;;
  esac
  case ",$enable," in
    *,rules,*) echo "Next: restart $app, then just say what you want." ;;
    *) echo "Next: run this again with --update --enable rules,hooks --apply to turn on the rules and the guards, or merge $engine/CLAUDE.fragment.md into $instructions yourself. Then restart $app." ;;
  esac
fi
