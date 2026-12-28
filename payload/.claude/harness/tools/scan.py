"""Read-only drift report for harness records. Never writes, moves or deletes.

Reports registered paths that are missing (with same-name candidates, usually a move),
documents that are not registered, files changed/added/renamed since a revision (git),
and verifying/closed features whose code changed after their recorded revision.
Git is used read-only when available; without git only the filesystem checks run.
"""
from pathlib import Path, PurePosixPath
import argparse
import json
import hashlib
import re
import subprocess
import sys

SKIP_DIRS = {'.git', 'node_modules', '__pycache__', '.venv', 'venv', 'bin', 'obj', 'dist', 'build', '.idea', '.vs'}
HARNESS_OWNED = {'docs/STATUS.md', 'docs/.records/LESSONS.md'}
# Records and the harness itself are not application code. docs/harness and tools/harness: the 1.x layout, in older revisions.
NOT_CODE = ('docs/.records/', 'docs/features/', 'docs/bugs/', 'docs/STATUS.md', '.claude/harness/', 'docs/harness/', 'tools/harness/')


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
        if not p.is_symlink() and p.is_file() and p.resolve().is_relative_to(root) and not SKIP_DIRS.intersection(rel.parts):
            yield PurePosixPath(*rel.parts).as_posix()


def git_bytes(root, *args):
    try:
        result = subprocess.run(['git','-C',str(root),*args], capture_output=True, timeout=15)
        return result.stdout if result.returncode == 0 else None
    except (OSError,subprocess.TimeoutExpired):
        return None


def renamed_paths(root, since):
    raw = git_bytes(root,'diff','--relative','--name-status','-z','-M',since,'--','.') if safe_rev(since) else None
    if raw is None:
        return None
    fields = iter(raw.decode('utf-8',errors='surrogateescape').rstrip('\0').split('\0') if raw else [])
    changes = []
    for status in fields:
        paths = [next(fields)]
        if status.startswith(('R','C')):
            paths.append(next(fields))
        changes.append((status[0], paths))
    return changes


def content_digest(data):
    return hashlib.sha256(data.replace(b'\r\n', b'\n')).hexdigest()


def scan(root, since=None, doc_dirs=('docs', 'specs')):
    root = Path(root).resolve()
    registry = root / 'docs/.records/registry.json'  # created with the first record
    data = json.loads(registry.read_text(encoding='utf-8')) if registry.exists() else {}
    records = [a for a in data.get('artifacts', []) if isinstance(a, dict)]
    by_path = {}
    for a in records:
        if isinstance(a.get('path'), str):
            by_path.setdefault(a['path'], []).append(a.get('id'))
    report = {'head': None, 'since': since, 'missing': [], 'unregistered': [], 'changed': [], 'stale': []}

    changes = renamed_paths(root,since) if since else []
    renames = {paths[0]:paths[1] for status, paths in changes or [] if status == 'R'}
    prefix = git(root,'rev-parse','--show-prefix') or ['']
    all_files = None
    content_cache = {}
    records_by_id = {record.get('id'):record for record in records}
    for path, ids in sorted(by_path.items()):
        registered = PurePosixPath(path)
        if registered.is_absolute() or '..' in registered.parts or ':' in path or chr(92) in path:
            continue
        if not (root / path).is_file():
            if all_files is None:
                all_files = list(files(root, root))
            name = PurePosixPath(path).name
            names = [f for f in all_files if PurePosixPath(f).name == name]
            explicit = renames.get(path)
            matches = []
            expected = set()
            for ident in ids:
                record = records_by_id[ident]
                stored = record.get('content_sha256')
                if isinstance(stored, str) and re.fullmatch(r'[0-9a-f]{64}',stored):
                    expected.add(stored)
                revision = since or record.get('revision')
                if safe_rev(revision):
                    previous = git_bytes(root,'show',f'{revision}:{prefix[0]}{path}')
                    if previous is not None:
                        expected.add(content_digest(previous))
            if len(expected) == 1:
                # Compare files of the same type, including candidates with a different basename.
                for candidate in all_files:
                    if PurePosixPath(candidate).suffix != registered.suffix:
                        continue
                    if candidate not in content_cache:
                        try:
                            content_cache[candidate] = content_digest((root/candidate).read_bytes())
                        except OSError:
                            content_cache[candidate] = None
                    if content_cache[candidate] in expected:
                        matches.append(candidate)
            confirmed = explicit if explicit in all_files else (matches[0] if len(matches) == 1 else None)
            report['missing'].append({'ids': ids, 'path': path, 'candidates': sorted(set(names+matches)),
                                      'confirmed_move': confirmed,
                                      'move_evidence': 'git-rename' if confirmed == explicit and confirmed
                                                       else 'unique-content' if confirmed else None})

    for d in doc_dirs:
        if (root / d).is_dir():
            for f in files(root, root / d):
                if f.endswith('.md') and f not in by_path and f not in HARNESS_OWNED:
                    report['unregistered'].append(f)

    head = git(root, 'rev-parse', 'HEAD')
    if head:
        report['head'] = head[0]
        if since:
            diff = changes
            if diff is None:
                report['changed'].append({'status': 'error', 'path': f'unknown revision {since}', 'ids': []})
            else:
                for status, paths in diff:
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
                    code = [p for p in diff if not p.startswith(NOT_CODE)]
                    if code:
                        report['stale'].append({'id': a.get('id'), 'reason': f'{len(code)} files changed since {a["revision"]}'})
    return report


def render(r):
    lines = [f'HEAD: {r["head"] or "no git"}' + (f'  since: {r["since"]}' if r['since'] else '')]
    lines.append(f'MISSING ({len(r["missing"])}) - registered path not found; candidates suggest a move')
    lines += [f'  {",".join(m["ids"])}  {m["path"]}  -> {", ".join(m["candidates"]) or "no candidate"}' for m in r['missing']]
    for item in r['missing']:
        if item.get('confirmed_move'):
            lines.append(f'    confirmed via {item["move_evidence"]}: {item["confirmed_move"]}')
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
