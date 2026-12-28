"""Move a harness 1.x project to the 2.x layout. Used by install.py --update; never runs on its own.

1.x kept the harness in docs/harness and tools/harness. 2.x keeps it in <agent folder>/harness, internal records in
docs/.records and the user's documents in docs/. plan() only reads; apply() writes under one recorded transaction.
Order matters: a hook command that points at a missing script exits 2, which blocks every tool call. So new files are
written first, then the references to them, and the old files are removed last.
"""
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, quote
import difflib
import json
import os
import re
import subprocess

OLD = ('docs/harness', 'tools/harness')
CONFIGS = ('.claude/settings.json', '.claude/settings.local.json', '.agents/hooks.json',
           'CLAUDE.md', 'CLAUDE.local.md', 'AGENTS.md')
DOT_FOLDERS = {'.claude', '.agents', '.github', '.husky', '.githooks', '.vscode', '.cursor', '.gemini', '.gitlab'}
SKIP = {'.git', 'node_modules', '__pycache__', '.venv', 'venv', 'bin', 'obj', 'dist', 'build'}
SECRET = re.compile(r'(^|/)(\.env[^/]*|secrets/.*|[^/]*\.(pem|key))$')
MENTION = re.compile(r'(?:docs|tools)(?:/|\\{1,2})harness(?![\w-]|\.\w)')
LINK = re.compile(r'(\]\()([^)\s#]+)((?:#[^)\s]*)?(?:\s+"[^"]*")?\))')
STATE_FOLDERS = (('.harness', 'harness'), ('.harness-update', 'harness-update'))


def is_legacy(target):
    return any((target / 'docs/harness' / name).is_file() for name in ('HARNESS-VERSION', 'POLICY.md'))


def git(root, *args):
    try:
        done = subprocess.run(['git', '-C', str(root), *args], capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def read_text(path):
    """Decoded text with its own line endings, or None for a missing, linked, binary or very large file."""
    try:
        if path.is_symlink() or path.stat().st_size > 2_000_000:
            return None
        data = path.read_bytes()
        return None if b'\0' in data else data.decode('utf-8')
    except (OSError, UnicodeDecodeError):
        return None


def project_files(root):
    listing = git(root, 'ls-files', '--cached', '--others', '--exclude-standard', '-z', '--', '.')
    if listing is not None:
        names = {os.fsdecode(n) for n in listing.split(b'\0') if n}
    else:
        names = set()
        for folder, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in SKIP]
            names.update((Path(folder) / f).relative_to(root).as_posix() for f in files)
    names.update(CONFIGS)
    for name in sorted(names):
        first = PurePosixPath(name).parts[0]
        hidden_folder = first.startswith('.') and '/' in name and first not in DOT_FOLDERS
        if not hidden_folder and not SECRET.search(name) and not name.startswith(tuple(o + '/' for o in OLD)):
            yield name


def relink(text, root, old, new, relocated):
    """Fix relative Markdown links after the file at `old` moves to `new` and other files move by `relocated`."""
    here, there = PurePosixPath(old).parent.as_posix(), PurePosixPath(new).parent.as_posix()

    def fix(match):
        link = match[2]
        if re.match(r'[a-zA-Z][\w+.-]*:|/|<', link):
            return match[0]
        before = os.path.normpath(os.path.join(here, unquote(link))).replace(os.sep, '/')
        if not (root / before).exists():
            return match[0]  # already broken, or not a file link
        after = relocated(before)
        if after == before and here == there:
            return match[0]
        target = os.path.relpath(after, there).replace(os.sep, '/')
        return match[1] + (quote(target) if '%' in link else target) + ('/' if link.endswith('/') else '') + match[3]
    return LINK.sub(fix, text)


class Plan:
    def __init__(self):
        self.changes = {}  # project path -> new bytes, or None to remove
        self.staged = {}   # project path -> new harness version of a file the project changed
        self.moved, self.references, self.left, self.notes, self.folders = [], [], [], [], []


def plan(target, engine, items, known, digest, relocate, project_data):
    """items: {install path: (payload path, bytes)} for every tool installed in this project."""
    result, changes = Plan(), {}
    old_files = [p for top in OLD if (target / top).is_dir() for p in sorted((target / top).rglob('*'))
                 if p.is_file() and '__pycache__' not in p.parts]
    where = {}
    for path in old_files:
        rel = path.relative_to(target).as_posix()
        if path.is_symlink():
            raise ValueError(f'Link refused: {rel}')
        untouched = digest(path.read_bytes()) in known.get(rel, ())
        if rel.startswith('tools/harness/'):
            if untouched:
                changes[rel] = None
            else:
                result.left.append(rel)  # a script the project wrote or changed: never moved or removed
        elif untouched and rel != 'docs/harness/checks.json':
            changes[rel] = None
        else:
            where[rel] = relocate(rel, engine=engine)

    def relocated(name):
        return where.get(name) or (name if name in result.left else relocate(name, True, engine))

    def convert(text, old, new, history):
        return relocate(relink(text, target, old, new, relocated), not history, engine)

    clashes = []
    for old, new in where.items():
        if (target / new).exists() or new in changes:
            clashes.append(f'{old} -> {new}')
            continue
        text = read_text(target / old)
        history = not new.startswith(engine + '/')  # records keep the commands that really ran
        changes[old] = None
        changes[new] = (target / old).read_bytes() if text is None else convert(text, old, new, history).encode('utf-8')
        result.moved.append((old, new))
        if new in items and items[new][0] not in project_data and digest(changes[new]) != digest(items[new][1]):
            result.staged[new] = items[new][1]
    if clashes:
        raise ValueError('These destinations already exist; rename or merge them first, nothing was changed: ' + ', '.join(clashes))

    for new, (payload_path, data) in items.items():
        if new in changes:
            continue
        path = target / new
        if not path.exists():
            changes[new] = data
        elif digest(path.read_bytes()) == digest(data):
            continue
        elif digest(path.read_bytes()) in known.get(payload_path, ()):
            changes[new] = data
        else:  # changed by the project: keep it, but its paths must follow the move
            result.staged[new] = data

    names = [n for n in project_files(target) if n not in changes and n not in result.left]
    hook = git(target, 'rev-parse', '--git-path', 'hooks/pre-commit')
    if hook:
        hook_path = Path(os.path.normpath(target / os.fsdecode(hook).strip()))
        if read_text(hook_path) and MENTION.search(read_text(hook_path)):
            if hook_path.is_relative_to(target):
                names.append(hook_path.relative_to(target).as_posix())
            else:
                result.notes.append(f'Update the harness path by hand in {hook_path}; commits stay blocked until you do.')
    for name in dict.fromkeys(names):
        text = read_text(target / name)
        if text is None:
            continue
        history = PurePosixPath(name).name.upper().startswith('CHANGELOG')
        new = convert(text, name, name, history)
        if new != text:
            changes[name] = new.encode('utf-8')
            result.references.append((name, text, new))
        rest = [line.strip() for line in new.splitlines() if MENTION.search(line)]
        if rest and not history:
            result.notes.append(f'Check by hand: {name} still mentions an old path: {rest[0][:120]}')

    for old, new in STATE_FOLDERS:
        if (target / old).is_dir() and not (target / old).is_symlink():
            if git(target, 'ls-files', '--', old):
                result.notes.append(f'{old}/ is tracked by git, so it stays where it is.')
            else:
                result.folders.append((old, f'{engine}/.state/legacy/{new}'))
    result.changes = changes
    return result


def show(result):
    print('Moving this project from the 1.x layout to the 2.x layout.')
    for old, new in result.moved:
        print(f'  move: {old} -> {new}')
    for old, new in result.folders:
        print(f'  move: {old}/ -> {new}/')
    for name, before, after in result.references:
        print(f'  update paths in: {name}')
        for line in difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm='', n=0):
            if line[:1] in '+-' and line[:3] not in ('+++', '---'):
                at = MENTION.search(line) if line[0] == '-' else re.search(r'docs/|harness', line)
                start = max(0, at.start() - 60) if at and len(line) > 200 else 0
                print(f'      {line[0]} {"..." if start else ""}{line[max(1, start):start + 200]}')
    removed = [n for n, data in result.changes.items() if data is None and n not in {o for o, _ in result.moved}]
    if removed:
        print(f'  remove {len(removed)} unchanged 1.x harness files from docs/harness and tools/harness')
    for name in result.left:
        print(f'  left in place (your own or changed script, no longer used by the harness): {name}')
    for name in result.staged:
        print(f'  kept with your changes, new version staged: {name}')
    for note in result.notes:
        print(f'  NOTE: {note}')


def order(changes, target):
    """New files, then changed files, then removals."""
    return sorted(changes, key=lambda n: (2 if changes[n] is None else 1 if (target / n).exists() else 0, n))


def tidy(target, names):
    """Remove folders that the move left empty. Python bytecode in them is generated, so it goes too."""
    for top in OLD:
        for cache in (target / top).rglob('__pycache__'):
            if all(p.suffix == '.pyc' for p in cache.iterdir()):
                for p in cache.iterdir():
                    p.unlink()
                cache.rmdir()
    folders = {target / parent for n in names for parent in PurePosixPath(n).parents if parent.as_posix() != '.'}
    folders |= {target / top for top in OLD}
    for folder in sorted(folders, key=lambda p: -len(p.parts)):
        try:
            folder.rmdir()  # fails, as it should, when anything is left inside
        except OSError:
            pass


def problems(target, engine, result, registry_before):
    """What must be true after the move. Any problem rolls the whole move back."""
    found = []
    registry = target / 'docs/.records/registry.json'
    if registry_before is not None:
        after = json.loads(registry.read_text(encoding='utf-8'))['artifacts'] if registry.is_file() else []
        if len(after) != len(registry_before):
            found.append('the registry lost records')
        for (existed, old), record in zip(registry_before, after):
            if existed and not (target / record['path']).is_file():
                found.append(f'registered file not found: {old} -> {record["path"]}')
    for name in result.changes:
        path = target / name
        if name.endswith('.json') and path.is_file() and name in CONFIGS:
            try:
                json.loads(path.read_text(encoding='utf-8'))
            except ValueError:
                found.append(f'not valid JSON any more: {name}')
        if name in CONFIGS or name.endswith('hooks/pre-commit'):
            text = re.sub(r'\\{1,2}', '/', read_text(path) or '')
            for script in sorted(set(re.findall(r'(?<![\w.-])((?:tools/harness|' + re.escape(engine) + r'/tools)/\w+\.py)', text))):
                if not (target / script).is_file():
                    found.append(f'{name} runs a missing script: {script}')
    return found


def registry_paths(target):
    """[(file existed, path)] of the 1.x registry, or None when there is none to carry over."""
    path = target / 'docs/harness/registry.json'
    if not path.is_file():
        return None
    try:
        records = json.loads(path.read_text(encoding='utf-8'))['artifacts']
        return [((target / r['path']).is_file(), r['path']) for r in records] or None
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError(f'docs/harness/registry.json cannot be read, fix it first: {exc}')
