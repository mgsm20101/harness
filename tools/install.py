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

TOOLS = ('claude', 'codex')
SCOPES = ('project', 'user')
# Skills that work without the project files (docs/harness, tools/harness, registry).
PORTABLE_SKILLS = ('harness-grill',)
SKILLS_DIR = {'claude': '.claude/skills', 'codex': '.agents/skills'}
USER_HOME = {'claude': '.claude', 'codex': '.agents'}

def default_target(tool, scope):
    if scope == 'project':
        raise ValueError('--target is required for a project install')
    return Path.home() / USER_HOME[tool]

def destination(relative, tool, scope):
    """Map a payload path to its install path, or None when it is not installed for this tool/scope."""
    parts = relative.parts
    is_skill = parts[:2] == ('.claude', 'skills') and len(parts) > 3
    if scope == 'user':
        if not is_skill or parts[2] not in PORTABLE_SKILLS:
            return None
        return Path('skills', *parts[2:])
    if parts[:2] == ('.claude', 'agents') and tool != 'claude':
        return None  # subagent files are Claude Code only; other tools run stages inline
    if is_skill:
        return Path(SKILLS_DIR[tool], *parts[2:])
    return relative

def install(source, target=None, apply=False, tool='claude', scope='project'):
    if tool not in TOOLS:
        raise ValueError(f'Unknown tool: {tool} (use {", ".join(TOOLS)})')
    if scope not in SCOPES:
        raise ValueError(f'Unknown scope: {scope} (use {", ".join(SCOPES)})')
    if not source.is_dir():
        raise ValueError(f'Missing payload directory: {source}')
    target = Path(target).absolute() if target else default_target(tool, scope)
    safe_path(target, Path('.'))
    if target.exists() and not target.is_dir():
        raise ValueError('Target is not a directory')
    pending, skipped = [], set()
    for src in sorted(source.rglob('*')):
        if '__pycache__' in src.parts or src.suffix == '.pyc':
            continue
        if src.is_symlink():
            raise ValueError(f'Source link refused: {src}')
        if not src.is_file():
            continue
        original = src.relative_to(source)
        relative = destination(original, tool, scope)
        if relative is None:
            skipped.add(original.parts[:3] if original.parts[:2] == ('.claude', 'skills') else original.parts[:2])
            continue
        dest = safe_path(target, relative)
        for parent in dest.parents:
            if parent.exists() and not parent.is_dir():
                raise ValueError(f'Parent is not a directory: {parent}')
        if dest.exists():
            if not dest.is_file() or dest.read_bytes() != src.read_bytes():
                raise ValueError(f'Conflict; no files installed: {dest}')
        else:
            pending.append((src, dest))
    print(f'{"APPLY" if apply else "PREVIEW"} ({tool}, {scope}) into {target}: {len(pending)} new files; existing identical files skipped')
    if skipped:
        reason = 'needs the project files' if scope == 'user' else f'not supported by {tool}'
        print(f'Not installed ({reason}): ' + ', '.join(sorted('/'.join(p) for p in skipped)))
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
    parser.add_argument('--target', help='project folder; for --scope user defaults to ~/.claude or ~/.agents')
    parser.add_argument('--tool', choices=TOOLS, default='claude')
    parser.add_argument('--scope', choices=SCOPES, default='project')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    try:
        install(Path(__file__).resolve().parents[1] / 'payload', args.target, args.apply, args.tool, args.scope)
    except (OSError, ValueError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        sys.exit(1)
