"""Additive installer. No deletion, replacement, shell or network calls."""
from pathlib import Path
import argparse
import sys

def safe_path(root, relative):
    p = root / relative
    # Only the target root and paths inside it are checked; links above the root
    # (e.g. macOS /var -> /private/var) are outside our control and harmless.
    for part in [p, *p.parents]:
        if not part.is_relative_to(root):
            break
        if part.is_symlink() or (hasattr(part, 'is_junction') and part.is_junction()):
            raise ValueError(f'Link/junction refused: {part}')
    if not p.resolve().is_relative_to(root.resolve()):
        raise ValueError(f'Outside target: {p}')
    return p

def install(source, target, apply=False):
    if not source.is_dir():
        raise ValueError(f'Missing payload directory: {source}')
    target = Path(target).absolute()
    safe_path(target, Path('.'))
    if target.exists() and not target.is_dir():
        raise ValueError('Target is not a directory')
    pending = []
    for src in sorted(source.rglob('*')):
        if '__pycache__' in src.parts or src.suffix == '.pyc':
            continue
        if src.is_symlink():
            raise ValueError(f'Source link refused: {src}')
        if not src.is_file():
            continue
        dest = safe_path(target, src.relative_to(source))
        for parent in dest.parents:
            if parent.exists() and not parent.is_dir():
                raise ValueError(f'Parent is not a directory: {parent}')
        if dest.exists():
            if not dest.is_file() or dest.read_bytes() != src.read_bytes():
                raise ValueError(f'Conflict; no files installed: {dest}')
        else:
            pending.append((src, dest))
    print(f'{"APPLY" if apply else "PREVIEW"}: {len(pending)} new files; existing identical files skipped')
    for src, dest in pending:
        print(dest)
        if apply:
            safe_path(target, dest.relative_to(target))
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open('xb') as handle:
                handle.write(src.read_bytes())
    return len(pending)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    try:
        install(Path(__file__).resolve().parents[1] / 'payload', Path(args.target), args.apply)
    except (OSError, ValueError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        sys.exit(1)
