"""Harness installer. Install is additive and aborts on any differing file.
--update replaces only files that match a known harness version, keeps changed files and stages
their new version under <agent folder>/harness/.state/updates/, and backs up every replaced file. A 1.x project is moved
to the 2.x layout in the same transaction (see migrate.py). --enable turns on the rules and hooks (see enable.py). Rollback previews by default and can remove unchanged
upgrade additions when explicitly applied. No shell or network calls."""
from pathlib import Path
from datetime import datetime
import argparse
import hashlib
import json
import re
import tempfile
import stat
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import enable as switch  # noqa: E402  (same folder)
import migrate  # noqa: E402

# The harness itself lives in one folder per project, inside the agent's own folder.
ENGINES = ('.claude/harness', '.agents/harness')
PAYLOAD_ENGINE = ENGINES[0]
# Project data shipped as a starter: created once, never replaced by an update.
PROJECT_DATA = {PAYLOAD_ENGINE + '/checks.json'}
PROJECT_FILES = {engine + '/checks.json' for engine in ENGINES}  # the same data at its install path
# Shipped without the dot, because npm drops files named .gitignore from a package.
RENAMED = {PAYLOAD_ENGINE + '/gitignore': '.gitignore'}
HOOK_TEMPLATES = {'settings.harness.json': 'claude', 'hooks.antigravity.json': 'antigravity'}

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

# 'any': every other agent that reads AGENTS.md and .agents/skills (see AGENTS-COMPAT.md in the harness folder).
TOOLS = ('claude', 'codex', 'antigravity', 'any')
SCOPES = ('project', 'user')
# Skills that work without the project files (harness folder, registry).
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

def default_engine(tool):
    return ENGINES[0] if tool == 'claude' else ENGINES[1]

def engine_folder(target, tool):
    """The harness folder of this project. A second agent uses the one that is already there, so there is only one."""
    return next((e for e in ENGINES if (target / e / 'HARNESS-VERSION').is_file()), default_engine(tool))

def installed_tools(target, tool):
    """Every agent the harness is installed for, plus this one: an update must keep them on the same version."""
    tools = {tool}
    if (target / SKILLS_DIR['claude'] / 'harness-workflow/SKILL.md').is_file():
        tools.add('claude')
    if (target / SKILLS_DIR['codex'] / 'harness-workflow/SKILL.md').is_file():
        if (target / AGENTS_DIR['antigravity'] / 'harness-critic.md').is_file():
            tools.add('antigravity')
        elif tool not in ('antigravity', 'any'):
            tools.add('codex')
    return sorted(tools, key=lambda name: (name != tool, name))

def capabilities(tool, scope, engine=None):
    project = scope == 'project'
    engine = engine or default_engine(tool)
    template = next((name for name, owner in HOOK_TEMPLATES.items() if owner == tool), None)
    return {'tool': tool, 'scope': scope, 'runtime': 'unverified',
            'skills': SKILLS_DIR[tool] if project else 'skills',
            'subagents': AGENTS_DIR.get(tool) if project else None,
            'engine': engine if project else None,
            'hook_template': f'{engine}/{template}' if project and template else None,
            'manual_entry': f'{engine}/CLAUDE.fragment.md' if project else 'skills/harness-grill/SKILL.md',
            'hooks_enabled_by_install': False,
            'fallback': 'Read the project instructions and workflow directly. Run supported stages inline.'}


def default_target(tool, scope):
    if scope == 'project':
        raise ValueError('--target is required for a project install')
    return Path.home() / USER_HOME[tool]

def destination(relative, tool, scope, engine=None):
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
    if parts[:2] == ('.claude', 'harness'):
        if HOOK_TEMPLATES.get(relative.name, tool) != tool:
            return None  # another agent's hooks
        name = RENAMED.get(relative.as_posix())
        return Path(engine or default_engine(tool), *([name] if name else parts[2:]))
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

def transform(relative, data, tool, engine=None):
    """Installed bytes of a payload file for this tool. Shared with tools/build_known_hashes.py."""
    parts, engine = Path(relative).parts, engine or default_engine(tool)
    if parts[:1] != ('.claude',):
        return data
    if engine != PAYLOAD_ENGINE:
        data = data.replace(PAYLOAD_ENGINE.encode(), engine.encode())
    if tool == 'claude' or parts[1:2] not in (('skills',), ('agents',)):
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

def updates_folder(scope, engine):
    return Path(engine, '.state', 'updates') if scope == 'project' else Path('.harness-update')

def already_staged(target, updates, dest, new):
    """True when an earlier update already staged this exact new version, so it is not staged twice."""
    updates = target / updates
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


def write_file(target, relative, data):
    path = safe_path(target, Path(relative))
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        atomic_write(path, data)
    else:
        with path.open('xb') as handle:
            handle.write(data)


def rollback(target, transaction, apply=False):
    target = Path(target).absolute()
    safe_path(target, Path('.'))
    if not isinstance(transaction, str) or not re.fullmatch(r'\d{8}-\d{6}(?:-\d{6})?', transaction):
        raise ValueError('Expected a transaction ID from the updates folder')
    homes = [Path(e, '.state', 'updates') for e in ENGINES] + [Path('.harness-update')]
    home = next((h for h in homes if (target / h / transaction / 'manifest.json').is_file()), homes[0])
    journal = safe_path(target, home / transaction)
    manifest = json.loads(safe_path(target, (journal/'manifest.json').relative_to(target)).read_text(encoding='utf-8'))
    if not isinstance(manifest, dict) or manifest.get('schema') not in (1, 2) or not isinstance(manifest.get('files'), list):
        raise ValueError('Invalid rollback manifest')
    layout = manifest['schema'] == 2  # a move from 1.x: it also moved records, removed files and updated the git hook
    changes, paths = [], set()
    for entry in manifest['files']:
        if not isinstance(entry, dict) or not isinstance(entry.get('path'), str):
            raise ValueError('Invalid rollback entry')
        relative = Path(entry['path'])
        if (relative.is_absolute() or '..' in relative.parts or not relative.parts
                or (relative.parts[0] == '.git' and not (layout and relative.as_posix() == '.git/hooks/pre-commit'))
                or any(relative.is_relative_to(h) for h in homes) or (relative.as_posix() in PROJECT_FILES and not layout)
                or relative in paths):
            raise ValueError(f'Invalid managed path: {relative}')
        paths.add(relative)
        destination = safe_path(target, relative)
        before, after = entry.get('before'), entry.get('after')
        if (after is None and not (layout and before)) or (
            after is not None and (not isinstance(after, str) or not re.fullmatch(r'[0-9a-f]{64}', after))) or (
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
    folders = []
    for pair in manifest.get('folders', []) if layout else []:
        if not isinstance(pair, list) or len(pair) != 2 or pair[0] not in dict(migrate.STATE_FOLDERS):
            raise ValueError('Invalid folder in the rollback manifest')
        old, new = (safe_path(target, Path(name)) for name in pair)
        if new.is_dir() and not old.exists():
            folders.append((new, old))
    # Restore first and remove last, so a hook never points at a missing script.
    changes.sort(key=lambda change: change[1] is None)
    print(f'{"APPLY" if apply else "PREVIEW"} ROLLBACK {transaction}: {len(changes)} managed files')
    for destination, backup, after in changes:
        print(f'  {"remove upgrade addition" if backup is None else "restore"}: {destination.relative_to(target)}')
        if apply:
            safe_path(target, destination.relative_to(target))
            current = exact_digest(destination.read_bytes()) if destination.exists() else None
            if current != after:
                raise ValueError(f'Rollback conflict: {destination}')
            if backup is None:
                destination.unlink()
            else:
                write_file(target, destination.relative_to(target), backup)
    for new, old in folders:
        print(f'  move back: {new.relative_to(target).as_posix()}/ -> {old.relative_to(target).as_posix()}/')
        if apply:
            new.rename(old)
    if apply and layout:
        migrate.tidy(target, [entry['path'] for entry in manifest['files']])
    return len(changes)


def ignored(target, engine):
    try:
        return subprocess.run(['git', '-C', str(target), 'check-ignore', '-q', f'{engine}/tools/check.py'],
                              capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def load_relocate(source):
    """The path rules live in the installed validator, which also needs them to read 1.x history."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('harness_validate', source / PAYLOAD_ENGINE / 'tools/validate.py')
    loaded = importlib.util.module_from_spec(spec)
    cached, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(loaded)
    finally:
        sys.dont_write_bytecode = cached
    return loaded.relocate


def hook_template(source, tool, engine):
    name = next((n for n, owner in HOOK_TEMPLATES.items() if owner == tool), None)
    relative = f'{PAYLOAD_ENGINE}/{name}'
    return json.loads(transform(relative, (source / relative).read_bytes(), tool, engine)) if name else None


def switch_on(source, target, tool, engine, chosen, known, update, planned):
    """What --enable changes in the project's own files. planned: contents this run already plans to write."""
    if not chosen and not (update and (target / switch.AGENTS_FILE).is_file()):
        return {}

    def read(name):
        path = safe_path(target, Path(name))
        if name in planned:
            return planned[name]
        return path.read_bytes() if path.is_file() else None
    fragment = PAYLOAD_ENGINE + '/CLAUDE.fragment.md'
    rules = transform(fragment, (source / fragment).read_bytes(), tool, engine)
    result, notes = switch.changes(target, tool, chosen, rules, hook_template(source, tool, engine), read,
                                   known.get(fragment, ()), digest, refresh=update)
    for name in result:
        print(f'  {"change" if read(name) is not None else "new"} (your own content stays): {target / name}')
    for note in notes:
        print(f'  note: {note}')
    return result


def move_layout(source, target, apply, tool, engine, updates, items, known, chosen):
    """Update a 1.x project and move it to the 2.x layout in one transaction."""
    before = migrate.registry_paths(target)
    result = migrate.plan(target, engine, items, known, digest, load_relocate(source), PROJECT_DATA)
    old = read_version(target / 'docs/harness/HARNESS-VERSION')
    print(f'{"APPLY" if apply else "PREVIEW"} UPDATE ({tool}) into {target}')
    print(f'Version: {old or "older than 1.8.0"} -> {read_version(source / PAYLOAD_ENGINE / "HARNESS-VERSION")}')
    migrate.show(result)
    result.changes.update(switch_on(source, target, tool, engine, chosen, known, True, result.changes))
    for name in result.changes:
        safe_path(target, Path(name))
    if not apply:
        return len(result.changes)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    journal = updates / stamp
    write_file(target, Path(engine, '.state', '.gitignore'), b'*\n')
    entries = []
    for name, data in result.changes.items():
        path = target / name
        current = path.read_bytes() if path.exists() else None
        if current is not None:
            write_file(target, journal / 'backup' / name, current)
        entries.append({'path': name, 'before': exact_digest(current) if current is not None else None,
                        'after': exact_digest(data) if data is not None else None})
    for name, data in result.staged.items():
        write_file(target, journal / 'new' / name, data)
    write_file(target, journal / 'manifest.json',
               (json.dumps({'schema': 2, 'files': entries, 'folders': result.folders}, indent=2) + '\n').encode('utf-8'))
    try:
        for name in migrate.order(result.changes, target):
            if result.changes[name] is None:
                safe_path(target, Path(name)).unlink()
            else:
                write_file(target, name, result.changes[name])
        for name, new in result.folders:
            safe_path(target, Path(new)).parent.mkdir(parents=True, exist_ok=True)
            safe_path(target, Path(name)).rename(target / new)
        migrate.tidy(target, [name for name, data in result.changes.items() if data is None])
        found = migrate.problems(target, engine, result, before)
        if found:
            raise ValueError('; '.join(found))
    except (OSError, ValueError, KeyError) as exc:
        print(f'The move failed ({exc}). Restoring the project.')
        rollback(target, stamp, True)
        raise ValueError(f'The move was undone, the project is as it was: {exc}')
    print(f'Moved. Undo with: --rollback {stamp} (backups in {journal.as_posix()})')
    print('Restart your agent now: a session that is already open may still call the old hook paths.')
    return len(result.changes)


def install(source, target=None, apply=False, tool='claude', scope='project', update=False, enable=''):
    chosen = switch.parse(enable)
    if chosen and scope != 'project':
        raise ValueError('--enable needs --scope project')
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
    legacy = scope == 'project' and migrate.is_legacy(target) and not any(
        (target / e / 'HARNESS-VERSION').is_file() for e in ENGINES)
    if legacy and not update:
        raise ValueError('Harness 1.x is installed here. Use --update to move it to the 2.x layout')
    engine = engine_folder(target, tool)
    updates = updates_folder(scope, engine)
    tools = installed_tools(target, tool) if update and scope == 'project' else [tool]
    pending, replace, stage, kept, skipped, conflicts, items = [], [], [], [], set(), [], {}
    for src in sorted(source.rglob('*')):
        if '__pycache__' in src.parts or src.suffix == '.pyc':
            continue
        if src.is_symlink():
            raise ValueError(f'Source link refused: {src}')
        if not src.is_file():
            continue
        original = src.relative_to(source)
        for each in tools:
            relative = destination(original, each, scope, engine)
            if relative is not None:
                items[relative.as_posix()] = (original.as_posix(), transform(original, src.read_bytes(), each, engine))
            elif each == tool and not (scope == 'project' and original.parts[:2] == ('.claude', 'harness')):
                skipped.add(original.parts[:3] if original.parts[:2] == ('.claude', 'skills') else original.parts[:2])
    if scope == 'project' and ('rules' in chosen and tool == 'claude' or update and (target / switch.RULES_FILE).is_file()):
        # A copy of the rules that Claude Code loads by itself; it is updated like any other harness file.
        fragment = PAYLOAD_ENGINE + '/CLAUDE.fragment.md'
        items[switch.RULES_FILE] = (fragment, transform(fragment, (source / fragment).read_bytes(), 'claude', engine))
    for relative, (original, data) in items.items():
        dest = safe_path(target, Path(relative))
        for parent in dest.parents:
            if parent.exists() and not parent.is_dir():
                raise ValueError(f'Parent is not a directory: {parent}')
        if dest.exists() and not dest.is_file():
            raise ValueError(f'Conflict; not a file: {dest}')
        if legacy:
            continue
        if not dest.exists():
            pending.append((data, dest))
            continue
        current = dest.read_bytes()
        if digest(current) == digest(data):
            continue
        if not update:
            conflicts.append(relative)
        elif original in PROJECT_DATA:
            kept.append(dest)  # project data, never replaced
        elif digest(current) in known.get(original, ()):
            replace.append((data, dest))  # an untouched older harness version
        elif not already_staged(target, updates, dest, data):
            stage.append((data, dest))  # changed by the project: keep it, stage the new version
    if scope == 'project' and target.is_dir() and ignored(target, engine):
        print(f'WARN: git ignores {engine}/. The pre-commit check and CI need it in the repository; '
              f'add the line !{engine}/ after the rule that ignores it.')
    if legacy:
        return move_layout(source, target, apply, tool, engine, updates, items, known, chosen)
    mode = 'UPDATE' if update else 'INSTALL'
    caps = capabilities(tool, scope, engine)
    print(f'Capabilities: skills={caps["skills"]}; subagents={caps["subagents"] or "inline"}; '
          f'hook template={caps["hook_template"] or "none"}; runtime unverified')
    print(f'{"APPLY" if apply else "PREVIEW"} {mode} ({tool}, {scope}) into {target}: '
          f'{len(pending)} new, {len(replace)} updated, {len(stage)} kept with new version staged; identical files skipped')
    if update:
        old = read_version(target / engine / 'HARNESS-VERSION')
        new = read_version(source / PAYLOAD_ENGINE / 'HARNESS-VERSION')
        print(f'Version: {old or "unknown"} -> {new or "unknown"}')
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
    extra = switch_on(source, target, tool, engine, chosen, known, update, {}) if scope == 'project' else {}
    if not apply:
        return len(pending) + len(replace) + len(extra)
    staging = None
    if (update or chosen) and (pending or replace or stage or extra):
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        staging = safe_path(target, updates / stamp)
    def write(dest, data, exclusive):
        safe_path(target, dest.relative_to(target))
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('xb' if exclusive else 'wb') as handle:
            handle.write(data)
    if staging:
        entries = []
        for data, dest in [*((data, target / name) for name, data in extra.items()), *pending, *replace]:
            relative = dest.relative_to(target)
            if relative.as_posix() in PROJECT_FILES:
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
    for name, data in extra.items():  # after the scripts, so a hook never points at a missing one
        write_file(target, name, data)
    for data, dest in stage:
        write(staging / 'new' / dest.relative_to(target), data, True)
    if staging:
        lines = ['# Harness update', '', f'Backups of replaced files: `backup/`.']
        if stage:
            lines += ['', 'These files were changed in this project, so they were kept. The new harness version of each is in `new/`.',
                      'Merge each one by hand, or ask Claude: "merge the harness update in ' + staging.relative_to(target).as_posix() + '".', '']
            lines += [f'- {dest.relative_to(target).as_posix()}' for _, dest in stage]
        write(staging / 'README.md', ('\n'.join(lines) + '\n').encode('utf-8'), True)
        print(f'Backups and staged files: {staging}\nUndo with: --rollback {staging.name}')
    return len(pending) + len(replace) + len(extra)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', help='project folder; for --scope user defaults to ~/.claude, ~/.agents (codex, any) or ~/.gemini/config (antigravity)')
    parser.add_argument('--tool', choices=TOOLS, default='claude')
    parser.add_argument('--scope', choices=SCOPES, default='project')
    parser.add_argument('--update', action='store_true', help='update an existing install (see module doc)')
    parser.add_argument('--enable', default='', metavar='rules,hooks',
                        help='also turn on the rules (.claude/rules/harness.md or a block in AGENTS.md) and the hooks (settings.json or hooks.json)')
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
        install(Path(__file__).resolve().parents[1] / 'payload', args.target, args.apply, args.tool, args.scope, args.update, args.enable)
    except (OSError, ValueError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        sys.exit(1)
