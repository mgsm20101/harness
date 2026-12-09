"""Read-only drift report for harness records. Never writes, moves or deletes.

Reports registered paths that are missing (with same-name candidates, usually a move),
documents that are not registered, files changed/added/renamed since a revision (git),
and verifying/closed features whose code changed after their recorded revision.
Git is used read-only when available; without git only the filesystem checks run.
"""
from pathlib import Path, PurePosixPath
import argparse
import json
import subprocess
import sys

SKIP_DIRS = {'.git', 'node_modules', '__pycache__', '.venv', 'venv', 'bin', 'obj', 'dist', 'build', '.idea', '.vs'}
HARNESS_OWNED = {'docs/harness/' + n for n in (
    'POLICY.md', 'WORKFLOW.md', 'WORKFLOW-EVALS.md', 'INTEGRATION.md', 'EXAMPLE.md', 'CLAUDE.fragment.md', 'STATUS.md', 'GUIDE.en.md', 'GUIDE.ar.md')}


def git(root, *args):
    try:
        out = subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True, check=False)
    except OSError:
        return None
    return out.stdout.splitlines() if out.returncode == 0 else None


def safe_rev(value):
    """A revision is passed to git as an argument; refuse anything that could read as an option."""
    return isinstance(value, str) and value.strip() == value and value != '' and not value.startswith('-')


def files(root, start):
    for p in sorted(start.rglob('*')):
        rel = p.relative_to(root)
        if p.is_file() and not SKIP_DIRS.intersection(rel.parts):
            yield PurePosixPath(*rel.parts).as_posix()


def scan(root, since=None, doc_dirs=('docs', 'specs')):
    root = Path(root).resolve()
    data = json.loads((root / 'docs/harness/registry.json').read_text(encoding='utf-8'))
    records = [a for a in data.get('artifacts', []) if isinstance(a, dict)]
    by_path = {}
    for a in records:
        if isinstance(a.get('path'), str):
            by_path.setdefault(a['path'], []).append(a.get('id'))
    report = {'head': None, 'since': since, 'missing': [], 'unregistered': [], 'changed': [], 'stale': []}

    all_files = None
    for path, ids in sorted(by_path.items()):
        if not (root / path).is_file():
            if all_files is None:
                all_files = list(files(root, root))
            name = PurePosixPath(path).name
            report['missing'].append({'ids': ids, 'path': path,
                                      'candidates': [f for f in all_files if PurePosixPath(f).name == name]})

    for d in doc_dirs:
        if (root / d).is_dir():
            for f in files(root, root / d):
                if (f.endswith('.md') and f not in by_path and f not in HARNESS_OWNED
                        and not f.startswith('docs/harness/templates/')):
                    report['unregistered'].append(f)

    head = git(root, 'rev-parse', 'HEAD')
    if head:
        report['head'] = head[0]
        if since:
            diff = git(root, 'diff', '--name-status', '-M', since) if safe_rev(since) else None
            if diff is None:
                report['changed'].append({'status': 'error', 'path': f'unknown revision {since}', 'ids': []})
            else:
                for line in diff:
                    parts = line.split('\t')
                    status, paths = parts[0][0], parts[1:]
                    ids = sorted({i for p in paths for i in by_path.get(p, [])})
                    report['changed'].append({'status': status, 'path': ' -> '.join(paths), 'ids': ids})
                for p in git(root, 'ls-files', '--others', '--exclude-standard') or []:
                    report['changed'].append({'status': '?', 'path': p, 'ids': by_path.get(p, [])})
        for a in records:
            if a.get('kind') == 'feature' and a.get('status') in ('verifying', 'closed') and a.get('revision'):
                diff = git(root, 'diff', '--name-only', a['revision']) if safe_rev(a['revision']) else None
                if diff is None:
                    report['stale'].append({'id': a.get('id'), 'reason': f'revision {a["revision"]} not found in git'})
                else:
                    code = [p for p in diff if not p.startswith('docs/harness/')]
                    if code:
                        report['stale'].append({'id': a.get('id'), 'reason': f'{len(code)} files changed since {a["revision"]}'})
    return report


def render(r):
    lines = [f'HEAD: {r["head"] or "no git"}' + (f'  since: {r["since"]}' if r['since'] else '')]
    lines.append(f'MISSING ({len(r["missing"])}) - registered path not found; candidates suggest a move')
    lines += [f'  {",".join(m["ids"])}  {m["path"]}  -> {", ".join(m["candidates"]) or "no candidate"}' for m in r['missing']]
    lines.append(f'UNREGISTERED ({len(r["unregistered"])}) - documents with no registry record')
    lines += [f'  {p}' for p in r['unregistered']]
    lines.append(f'CHANGED ({len(r["changed"])}) - A added, M modified, D deleted, R renamed, ? untracked')
    lines += [f'  {c["status"]}  {c["path"]}' + (f'  [{",".join(c["ids"])}]' if c['ids'] else '') for c in r['changed']]
    lines.append(f'STALE ({len(r["stale"])}) - verifying/closed features needing fresh evidence')
    lines += [f'  {s["id"]}: {s["reason"]}' for s in r['stale']]
    return '\n'.join(lines)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--root', default='.')
    parser.add_argument('--since', help='commit or tag of the last sync (git only)')
    parser.add_argument('--docs', default='docs,specs', help='comma-separated folders searched for unregistered documents')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    try:
        result = scan(args.root, args.since, tuple(d for d in args.docs.split(',') if d))
    except (OSError, ValueError) as exc:
        print(f'ERROR: cannot read registry: {exc}', file=sys.stderr)
        sys.exit(1)
    print(json.dumps(result, indent=2) if args.json else render(result))
