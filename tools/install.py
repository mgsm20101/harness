"""Harness installer. Install is additive and aborts on any differing file.
--update replaces only files that match a known harness version, keeps changed files and stages
their new version under .harness-update/, and backs up every replaced file. Rollback previews by default and can remove unchanged upgrade additions when explicitly applied. No shell or network calls."""
from pathlib import Path
from datetime import datetime
import argparse
import hashlib
import json
import re
import tempfile
import stat
import sys

# Project data shipped as a starter: created once, never replaced by an update.
PROJECT_DATA = {'docs/harness/registry.json', 'docs/harness/STATUS.md', 'docs/harness/LESSONS.md', 'docs/harness/checks.json'}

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

# 'any': every other agent that reads AGENTS.md and .agents/skills (see docs/harness/AGENTS-COMPAT.md).
TOOLS = ('claude', 'codex', 'antigravity', 'any')
SCOPES = ('project', 'user')
# Skills that work without the project files (docs/harness, tools/harness, registry).
PORTABLE_SKILLS = ('harness-grill',)
SKILLS_DIR = {'claude': '.claude/skills', 'codex': '.agents/skills', 'antigravity': '.agents/skills',
              'any': '.agents/skills'}
USER_HOME = {'claude': '.claude', 'codex': '.agents', 'antigravity': '.gemini/config', 'any': '.agents'}
# Subagents: Claude Code reads .claude/agents; Antigravity reads .agents/agents (converted by transform()).
AGENTS_DIR = {'claude': '.claude/agents', 'antigravity': '.agents/agents'}
# Claude Code tool grants -> Antigravity tool names (Antigravity docs, "Migrate from Claude Code").
# An unknown name can hang an Antigravity subagent, so only these are ever written.
ANTIGRAVITY_TOOLS = {'Read': 'read_file', 'Grep': 'read_file', 'Glob': 'read_file', 'Edit': 'edit_file',
                     'MultiEdit': 'edit_file', 'Write': 'write_file', 'Bash': 'run_command'}

def capabilities(tool, scope):
    project = scope == 'project'
    return {'tool': tool, 'scope': scope, 'runtime': 'unverified',
            'skills': SKILLS_DIR[tool] if project else 'skills',
            'subagents': AGENTS_DIR.get(tool) if project else None,
            'hook_template': {'claude':'docs/harness/settings.harness.json',
                              'antigravity':'docs/harness/hooks.antigravity.json'}.get(tool) if project else None,
            'manual_entry': 'docs/harness/CLAUDE.fragment.md' if project else 'skills/harness-grill/SKILL.md',
            'hooks_enabled_by_install': False,
            'fallback': 'Read the project instructions and workflow directly. Run supported stages inline.'}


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
    if parts[:2] == ('.claude', 'agents'):
        if tool not in AGENTS_DIR:
            return None  # this tool has no subagent files; it runs the stages inline
        return Path(AGENTS_DIR[tool], *parts[2:])
    if is_skill:
        return Path(SKILLS_DIR[tool], *parts[2:])
    return relative

def antigravity_agent(text):
    """Claude Code subagent -> Antigravity custom agent: mapped tools, subagent only."""
    lines = text.split('\n')
    if lines[0] != '---' or '---' not in lines[1:]:
        raise ValueError('subagent file without frontmatter')
    end = lines.index('---', 1)
    head = []
    for line in lines[1:end]:
        if line.startswith('tools:'):
            names = []
            for name in line[len('tools:'):].split(','):
                mapped = ANTIGRAVITY_TOOLS.get(name.strip())
                if mapped is None:
                    raise ValueError(f'no Antigravity tool for {name.strip()!r}')
                if mapped not in names:
                    names.append(mapped)
            line = 'tools: [' + ', '.join(names) + ']'
        head.append(line)
    head += ['subagent: true', 'mainAgent: false']
    return '\n'.join(['---', *head, *lines[end:]])

def transform(relative, data, tool):
    """Installed bytes of a payload file for this tool. Shared with tools/build_known_hashes.py."""
    parts = Path(relative).parts
    if tool == 'claude' or parts[:1] != ('.claude',) or parts[1:2] not in (('skills',), ('agents',)):
        return data
    text = data.decode('utf-8').replace('.claude/skills/', SKILLS_DIR[tool] + '/')
    if tool in AGENTS_DIR:
        text = text.replace('.claude/agents/', AGENTS_DIR[tool] + '/')
    if parts[1] == 'agents' and tool == 'antigravity':
        text = antigravity_agent(text)
    return text.encode('utf-8')

def digest(data):
    """Line-ending independent hash; must match tools/build_known_hashes.py."""
    return hashlib.sha256(data.replace(b'\r\n', b'\n')).hexdigest()

def load_known(source):
    path = Path(source).parent / 'tools' / 'known_hashes.json'
    if not path.is_file():
        return {}
    return {k: set(v) for k, v in json.loads(path.read_text(encoding='utf-8')).items()}

def read_version(path):
    return path.read_text(encoding='utf-8').strip() if path.is_file() else None

def already_staged(target, dest, new):
    """True when an earlier update already staged this exact new version, so it is not staged twice."""
    updates = target / '.harness-update'
    if not updates.is_dir():
        return False
    rel = dest.relative_to(target)
    data = digest(new)
    return any((d / 'new' / rel).is_file() and digest((d / 'new' / rel).read_bytes()) == data for d in updates.iterdir())

def exact_digest(data):
    return hashlib.sha256(data).hexdigest()


def atomic_write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        temporary.write_bytes(data)
        temporary.chmod(stat.S_IMODE(path.stat().st_mode))
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def rollback(target, transaction, apply=False):
    target = Path(target).absolute()
    safe_path(target, Path('.'))
    if not isinstance(transaction, str) or not re.fullmatch(r'\d{8}-\d{6}(?:-\d{6})?', transaction):
        raise ValueError('Expected a transaction ID from .harness-update')
    journal = safe_path(target, Path('.harness-update', transaction))
    manifest = json.loads(safe_path(target, (journal/'manifest.json').relative_to(target)).read_text(encoding='utf-8'))
    if not isinstance(manifest, dict) or manifest.get('schema') != 1 or not isinstance(manifest.get('files'), list):
        raise ValueError('Invalid rollback manifest')
    changes, paths = [], set()
    for entry in manifest['files']:
        if not isinstance(entry, dict) or not isinstance(entry.get('path'), str):
            raise ValueError('Invalid rollback entry')
        relative = Path(entry['path'])
        if (relative.is_absolute() or '..' in relative.parts or not relative.parts
                or relative.parts[0] in ('.git', '.harness-update') or relative.as_posix() in PROJECT_DATA
                or relative in paths):
            raise ValueError(f'Invalid managed path: {relative}')
        paths.add(relative)
        destination = safe_path(target, relative)
        before, after = entry.get('before'), entry.get('after')
        if not isinstance(after, str) or not re.fullmatch(r'[0-9a-f]{64}', after) or (
            before is not None and (not isinstance(before, str) or not re.fullmatch(r'[0-9a-f]{64}', before))
        ):
            raise ValueError(f'Invalid manifest fingerprint: {relative}')
        current = exact_digest(destination.read_bytes()) if destination.exists() else None
        if current == before:
            continue
        if current != after:
            raise ValueError(f'Rollback conflict, file changed after upgrade: {relative}')
        backup_data = None
        if before is not None:
            backup = safe_path(target, (journal/'backup'/relative).relative_to(target))
            backup_data = backup.read_bytes()
            if exact_digest(backup_data) != before:
                raise ValueError(f'Rollback backup changed: {relative}')
        changes.append((destination, backup_data, after))
    print(f'{"APPLY" if apply else "PREVIEW"} ROLLBACK {transaction}: {len(changes)} managed files')
    for destination, backup, after in changes:
        print(f'  {"remove upgrade addition" if backup is None else "restore"}: {destination.relative_to(target)}')
        if apply:
            safe_path(target, destination.relative_to(target))
            if exact_digest(destination.read_bytes()) != after:
                raise ValueError(f'Rollback conflict: {destination}')
            if backup is None:
                destination.unlink()
            else:
                atomic_write(destination, backup)
    return len(changes)


def install(source, target=None, apply=False, tool='claude', scope='project', update=False):
    if tool not in TOOLS:
        raise ValueError(f'Unknown tool: {tool} (use {", ".join(TOOLS)}; "any" fits other agents)')
    if scope not in SCOPES:
        raise ValueError(f'Unknown scope: {scope} (use {", ".join(SCOPES)})')
    if not source.is_dir():
        raise ValueError(f'Missing payload directory: {source}')
    target = Path(target).absolute() if target else default_target(tool, scope)
    safe_path(target, Path('.'))
    if target.exists() and not target.is_dir():
        raise ValueError('Target is not a directory')
    known = load_known(source) if update else {}
    pending, replace, stage, kept, skipped, conflicts = [], [], [], [], set(), []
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
        data = transform(original, src.read_bytes(), tool)
        for parent in dest.parents:
            if parent.exists() and not parent.is_dir():
                raise ValueError(f'Parent is not a directory: {parent}')
        if not dest.exists():
            pending.append((data, dest))
            continue
        if not dest.is_file():
            raise ValueError(f'Conflict; not a file: {dest}')
        current = dest.read_bytes()
        if digest(current) == digest(data):
            continue
        if not update:
            conflicts.append(relative.as_posix())
            continue
        if original.as_posix() in PROJECT_DATA:
            kept.append(dest)  # project data, never replaced
        elif digest(current) in known.get(original.as_posix(), ()):
            replace.append((data, dest))  # an untouched older harness version
        elif not already_staged(target, dest, data):
            stage.append((data, dest))  # changed by the project: keep it, stage the new version
    mode = 'UPDATE' if update else 'INSTALL'
    caps = capabilities(tool, scope)
    print(f'Capabilities: skills={caps["skills"]}; subagents={caps["subagents"] or "inline"}; '
          f'hook template={caps["hook_template"] or "none"}; runtime unverified')
    print(f'{"APPLY" if apply else "PREVIEW"} {mode} ({tool}, {scope}) into {target}: '
          f'{len(pending)} new, {len(replace)} updated, {len(stage)} kept with new version staged; identical files skipped')
    if update:
        old = read_version(target / 'docs/harness/HARNESS-VERSION')
        new = read_version(source / 'docs/harness/HARNESS-VERSION')
        print(f'Version: {old or "older than 1.8.0 (no HARNESS-VERSION)"} -> {new or "unknown"}')
    if skipped:
        reason = 'needs the project files' if scope == 'user' else f'not supported by {tool}'
        print(f'Not installed ({reason}): ' + ', '.join(sorted('/'.join(p) for p in skipped)))
    for label, items in (('new', pending), ('update', replace), ('staged', stage)):
        for _, dest in items:
            print(f'  {label}: {dest}')
    for dest in kept:
        print(f'  kept (project data): {dest}')
    if conflicts:
        raise ValueError('Conflict; no files installed (use --update to preserve custom files): '
                         + ', '.join(conflicts))
    if not apply:
        return len(pending) + len(replace)
    staging = None
    if update and (pending or replace or stage):
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        staging = safe_path(target, Path('.harness-update', stamp))
    def write(dest, data, exclusive):
        safe_path(target, dest.relative_to(target))
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('xb' if exclusive else 'wb') as handle:
            handle.write(data)
    if staging:
        entries = []
        for data, dest in [*pending, *replace]:
            relative = dest.relative_to(target)
            if relative.as_posix() in PROJECT_DATA:
                continue
            before = dest.read_bytes() if dest.exists() else None
            if before is not None:
                write(staging / 'backup' / relative, before, True)
            entries.append({'path': relative.as_posix(),
                            'before': exact_digest(before) if before is not None else None,
                            'after': exact_digest(data)})
        write(staging/'manifest.json', (json.dumps({'schema': 1,'files': entries},indent=2)+'\n').encode(), True)
    for data, dest in pending:
        write(dest, data, True)
    for data, dest in replace:
        atomic_write(safe_path(target, dest.relative_to(target)),data)
    for data, dest in stage:
        write(staging / 'new' / dest.relative_to(target), data, True)
    if staging:
        lines = ['# Harness update', '', f'Backups of replaced files: `backup/`.']
        if stage:
            lines += ['', 'These files were changed in this project, so they were kept. The new harness version of each is in `new/`.',
                      'Merge each one by hand, or ask Claude: "merge the harness update in ' + staging.relative_to(target).as_posix() + '".', '']
            lines += [f'- {dest.relative_to(target).as_posix()}' for _, dest in stage]
        write(staging / 'README.md', ('\n'.join(lines) + '\n').encode('utf-8'), True)
        print(f'Backups and staged files: {staging}')
    return len(pending) + len(replace)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', help='project folder; for --scope user defaults to ~/.claude, ~/.agents (codex, any) or ~/.gemini/config (antigravity)')
    parser.add_argument('--tool', choices=TOOLS, default='claude')
    parser.add_argument('--scope', choices=SCOPES, default='project')
    parser.add_argument('--update', action='store_true', help='update an existing install (see module doc)')
    parser.add_argument('--capabilities', action='store_true', help='report available integration files without writing')
    parser.add_argument('--rollback', help='preview rollback of a recorded upgrade transaction')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    try:
        if args.capabilities:
            print(json.dumps(capabilities(args.tool,args.scope),indent=2))
            sys.exit(0)
        if args.rollback:
            if not args.target or args.update:
                raise ValueError('--rollback requires --target and cannot be combined with --update')
            rollback(args.target,args.rollback,args.apply)
            sys.exit(0)
        install(Path(__file__).resolve().parents[1] / 'payload', args.target, args.apply, args.tool, args.scope, args.update)
    except (OSError, ValueError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        sys.exit(1)
