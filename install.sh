#!/bin/sh
# Quick install of the harness into a project, from a git repository or a local folder.
# Usage: ./install.sh --target DIR [--source GIT_URL|DIR] [--ref BRANCH_OR_TAG] [--apply]
# Without --apply it only previews. The installer never overwrites; any differing file aborts.
set -eu

target='' source=$(cd "$(dirname "$0")" && pwd) ref='' apply=''
while [ $# -gt 0 ]; do
  case "$1" in
    --target) target=$2; shift 2 ;;
    --source) source=$2; shift 2 ;;
    --ref) ref=$2; shift 2 ;;
    --apply) apply=--apply; shift ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done
[ -n "$target" ] || { echo 'Usage: install.sh --target DIR [--source GIT_URL|DIR] [--ref REF] [--apply]' >&2; exit 2; }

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
    if [ -n "$ref" ]; then git clone --quiet --depth 1 --branch "$ref" -- "$source" "$staging/pkg"
    else git clone --quiet --depth 1 -- "$source" "$staging/pkg"; fi
    root="$staging/pkg" ;;
  *) root=$source ;;
esac

[ -f "$root/tools/install.py" ] && [ -d "$root/payload" ] || { echo "Not a harness package: $root" >&2; exit 1; }

"$py" "$root/tools/install.py" --target "$target" ${apply:+"$apply"}
if [ -n "$apply" ]; then
  "$py" "$target/tools/harness/validate.py" --root "$target"
  echo 'Next: merge docs/harness/CLAUDE.fragment.md into the project CLAUDE.md, then restart Claude Code.'
else
  echo 'Preview only. Rerun with --apply to install.'
fi
