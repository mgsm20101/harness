"""Read-only version helper: finds the project's version, checks it is consistent, computes the next one.

Change classes (see .claude/harness/WORKFLOW.md): major -> MAJOR, feature -> MINOR, small -> PATCH, chore -> none.
Before 1.0.0 a breaking change bumps MINOR and features/fixes bump PATCH.
Never writes files: harness-release applies the result.
"""
from pathlib import Path
import argparse
import json
import re
import sys

SEMVER = re.compile(r'^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z.-]+))?(?:\+([0-9A-Za-z.-]+))?$')
CLASSES = ('major', 'feature', 'small', 'chore')
SKIP_DIRS = {'.git', 'node_modules', '__pycache__', '.venv', 'venv', 'bin', 'obj', 'dist', 'build'}
TOML_VERSION = re.compile(r'^\s*version\s*=\s*"([^"]+)"', re.M)
XML_VERSION = re.compile(r'<Version>\s*([^<\s]+)\s*</Version>')


def parse(version):
    m = SEMVER.match(version or '')
    if not m:
        raise ValueError(f'not a semantic version: {version!r}')
    return int(m[1]), int(m[2]), int(m[3])


def next_version(current, change_class):
    if change_class not in CLASSES:
        raise ValueError(f'unknown change class: {change_class!r} (use {", ".join(CLASSES)})')
    major, minor, patch = parse(current)
    if change_class == 'chore':
        return f'{major}.{minor}.{patch}'
    if major == 0:  # 0.x: breaking -> minor, everything else -> patch
        return f'0.{minor + 1}.0' if change_class == 'major' else f'0.{minor}.{patch + 1}'
    if change_class == 'major':
        return f'{major + 1}.0.0'
    if change_class == 'feature':
        return f'{major}.{minor + 1}.0'
    return f'{major}.{minor}.{patch + 1}'


def find_versions(root):
    """Return [(relative path, version string)] from common version sources."""
    root = Path(root)
    found = []
    def add(path, value):
        found.append((path.relative_to(root).as_posix(), value.strip()))
    if (root / 'VERSION').is_file():
        add(root / 'VERSION', (root / 'VERSION').read_text(encoding='utf-8').strip())
    if (root / 'package.json').is_file():
        try:
            value = json.loads((root / 'package.json').read_text(encoding='utf-8')).get('version')
            if isinstance(value, str):
                add(root / 'package.json', value)
        except ValueError:
            pass
    for name in ('pyproject.toml', 'Cargo.toml'):
        p = root / name
        if p.is_file():
            m = TOML_VERSION.search(p.read_text(encoding='utf-8'))
            if m:
                add(p, m[1])
    for p in sorted(root.rglob('*')):
        if p.suffix in ('.csproj', '.props') and p.is_file() and not SKIP_DIRS.intersection(p.relative_to(root).parts):
            m = XML_VERSION.search(p.read_text(encoding='utf-8', errors='replace'))
            if m:
                add(p, m[1])
    return found


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--root', default='.')
    parser.add_argument('--current', help='current version; default: the one found in the project')
    parser.add_argument('--class', dest='change_class', choices=CLASSES, help='change class to compute the next version')
    args = parser.parse_args()
    try:
        found = find_versions(args.root)
        for path, value in found:
            print(f'{path}: {value}')
        values = {v for _, v in found}
        if len(values) > 1:
            print(f'ERROR: inconsistent versions: {", ".join(sorted(values))}', file=sys.stderr)
            sys.exit(1)
        current = args.current or (values.pop() if values else None)
        if not current:
            print('No version source found (VERSION, package.json, pyproject.toml, Cargo.toml, *.csproj, *.props). Pass --current.')
            sys.exit(1 if args.change_class else 0)
        parse(current)
        print(f'current: {current}')
        if args.change_class:
            print(f'next ({args.change_class}): {next_version(current, args.change_class)}')
    except (OSError, ValueError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        sys.exit(1)
