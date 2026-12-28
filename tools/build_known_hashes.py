"""Rebuild tools/known_hashes.json: the hash of every payload file in every committed version and the working tree.

The installer's --update uses it to tell an untouched harness file from an older version (safe to replace)
apart from a file the project changed (kept; the new version is staged next to it).
Run before each release: python tools/build_known_hashes.py
"""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from install import ENGINES, TOOLS, transform  # noqa: E402  (installed bytes differ per tool for skills and agents)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'tools' / 'known_hashes.json'


def digest(data):
    """Line-ending independent hash, so CRLF checkouts of old versions still match."""
    return hashlib.sha256(data.replace(b'\r\n', b'\n')).hexdigest()


def git(*args, stdin=None):
    return subprocess.run(['git', '-C', str(ROOT), *args], input=stdin, capture_output=True, check=True).stdout


def committed():
    """(payload path, bytes) of every version of every payload file, read by one git process."""
    versions = set()
    for rev in git('rev-list', 'HEAD', '--', 'payload').decode().split():
        for line in git('ls-tree', '-r', rev, '--', 'payload').decode().splitlines():
            info, name = line.split('\t', 1)
            versions.add((name[len('payload/'):], info.split()[2]))
    versions = sorted(versions)
    out, at = git('cat-file', '--batch', stdin='\n'.join(blob for _, blob in versions).encode() + b'\n'), 0
    for name, _ in versions:
        end = out.index(b'\n', at)
        size = int(out[at:end].split()[2])
        yield name, out[end + 1:end + 1 + size]
        at = end + 1 + size + 1


def build():
    known = {}
    def add(path, data):
        known.setdefault(path, set()).add(digest(data))
        for tool, engine in ((t, e) for t in TOOLS for e in ENGINES):
            try:
                known[path].add(digest(transform(path, data, tool, engine)))
            except (ValueError, UnicodeDecodeError):
                pass  # an old file the transform cannot read; its plain hash is still there
    for name, data in committed():
        add(name, data)
    payload = ROOT / 'payload'
    for p in payload.rglob('*'):
        if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc':
            add(p.relative_to(payload).as_posix(), p.read_bytes())
    return {path: sorted(hashes) for path, hashes in sorted(known.items())}


if __name__ == '__main__':
    OUT.write_text(json.dumps(build(), indent=1) + '\n', encoding='utf-8', newline='\n')
    print(f'wrote {OUT.relative_to(ROOT)}')
