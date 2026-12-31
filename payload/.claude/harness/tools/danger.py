"""Finds shell commands and file rewrites that destroy work. Used by hooks.py; it never runs the command.

check(command, ...) returns the findings, worst first. Two levels:
  deny  what cannot be brought back or hits everyone (a drive, the home folder, .git, a force push, DROP DATABASE)
  ask   what loses local work or data; the finding says what would be lost, so the user can decide

It reads the text of the command, so it is a safety net and not a sandbox: a script that deletes from the inside,
a command built at run time and an alias are not seen. Git and backups stay the real protection.
"""
from collections import Counter, namedtuple
from pathlib import Path
import glob
import os
import re
import shlex
import subprocess
import tempfile

Finding = namedtuple('Finding', 'level what lost instead')
WINDOWS = os.name == 'nt'
SEPARATORS = ';&|()<>\n'
SHELLS = {'bash', 'sh', 'zsh', 'dash', 'ksh'}
POWERSHELLS = {'powershell', 'pwsh'}
SQL_CLIENTS = {'psql', 'mysql', 'mariadb', 'sqlite3', 'sqlcmd', 'osql', 'invoke-sqlcmd', 'duckdb', 'clickhouse-client',
               'cockroach', 'snowsql', 'usql', 'bq', 'mongosh', 'mongo'}
REMOVERS = {'rm', 'remove-item', 'ri', 'rmdir', 'rd', 'del', 'erase'}
CHANGE_FOLDER = {'cd', 'chdir', 'pushd', 'set-location', 'sl', 'push-location'}
# Words before the real command. Their own options are skipped too.
LEADERS = {'sudo', 'doas', 'command', 'env', 'exec', 'nohup', 'time', 'builtin', 'then', 'do', 'else', 'if', 'while', '!',
           'npx', 'pnpx', 'bunx', 'winpty', 'call', 'start'}
RUNNERS = {('uv', 'run'), ('poetry', 'run'), ('pipenv', 'run'), ('pnpm', 'exec'), ('pnpm', 'dlx'), ('yarn', 'dlx'), ('bundle', 'exec')}
# Folders a tool builds again. CACHES are never anything else; the others only count when git ignores them.
CACHES = {'node_modules', '__pycache__', '.pytest_cache', '.mypy_cache', '.ruff_cache', '.next', '.nuxt', '.turbo',
          '.parcel-cache', '.angular', '.gradle', '.tox', '.nyc_output'}
BUILDS = {'dist', 'build', 'out', 'bin', 'obj', 'target', 'coverage', 'htmlcov', '.cache', 'tmp', 'temp', '.venv', 'venv', 'logs'}
JUNK = re.compile(r'(\*\.(pyc|pyo|log|tmp|temp|bak|swp|orig|rej|o|class)|__pycache__|\.DS_Store|Thumbs\.db|\*~)', re.I)
SYSTEM = {'/bin', '/boot', '/dev', '/etc', '/home', '/lib', '/lib64', '/opt', '/proc', '/root', '/sbin', '/srv', '/sys', '/usr', '/var',
          '/users', '/applications', '/library', '/system'}
WINDOWS_SYSTEM = {'windows', 'users', 'program files', 'program files (x86)', 'programdata'}
MANY = 10     # more files than this in one plain delete is asked about
REWRITE = 50  # a smaller file is never asked about

HEREDOC = re.compile(r'<<-?[ \t]*([\'"]?)(\w+)\1([^\n]*)\n(.*?)(?:\n[ \t]*\2[ \t]*(?=\n|$|\))|\Z)', re.S)
HERE_STRING = re.compile(r'@([\'"])[ \t]*\r?\n.*?\n\1@', re.S)
QUOTED = r"'[^']*'|\"(?:\\.|[^\"\\])*\""
NOISE = re.compile(QUOTED + r'|\\.|(?P<comment>(?:(?<=[\s;&|()])|^)#[^\n]*)|(?P<redirect>(?:\d|&)?>>?[ \t]*(?:&\d|[^\s;&|()<>]+))', re.S)

FORCE_PUSH = 'push without force. If history really must be rewritten, the user runs it: git push --force-with-lease'
# (level, pattern on "<program> <arguments>", what it does, the safe way)
RULES = [(level, re.compile(pattern, re.I), what, instead) for level, pattern, what, instead in (
    ('deny', r'^(mkfs(\.\w+)?|diskpart|format-volume|clear-disk|initialize-disk)\b|^format [a-z]:', 'erases a disk', ''),
    ('deny', r'^dd\b.*\bof=(/dev/(?!null|stdout|stderr)|\\\\\.\\)', 'writes over a disk', ''),
    ('deny', r'^(vssadmin|wbadmin) .*\bdelete\b|^cipher /w', 'deletes backups or makes files unrecoverable', ''),
    ('deny', r'^dropdb\b', 'deletes a database', 'back it up (pg_dump), then the user deletes it'),
    ('ask', r'^(docker|podman)\b.* volume (rm|remove|prune)\b', 'deletes Docker volumes and the data in them', 'docker volume ls'),
    ('ask', r'^(docker|podman)\b.* system prune\b', 'deletes every unused container, image and network', 'docker system df'),
    ('ask', r'^(docker-compose|(docker|podman) compose)\b.* down\b.* (-v|--volumes)\b', 'stops the services and deletes their volumes', 'down without -v'),
    ('ask', r'^(terraform|tofu|terragrunt|pulumi|cdk)\b.* (destroy\b|-destroy\b)', 'destroys real infrastructure', 'plan -destroy, to see the list'),
    ('ask', r'^(kubectl|oc)\b.* delete\b|^helm (uninstall|delete)\b', 'deletes resources from the cluster', '--dry-run=client'),
    ('ask', r'^aws s3 (rm\b.* --recursive|rb\b)|^aws .*\bdelete-|^(az|gcloud) .*\bdelete\b|^gsutil .*\brm\b', 'deletes cloud resources', 'list them first'),
    ('ask', r'^gh (repo|release) delete\b|^npm unpublish\b|^heroku .*(destroy|pg:reset)', 'deletes something published', ''),
    ('ask', r'^dotnet[ -]ef database drop\b|\bprisma (migrate reset|db push\b.* --(force-reset|accept-data-loss))'
            r'|\bdb:(drop|reset|purge)\b|\b(migrate:(fresh|reset)|db:wipe)\b|\bmanage\.py (flush|reset_db)\b', 'deletes the data of a database', 'a new migration'),
    ('ask', r'^redis-cli\b.* flush(all|db)\b', 'deletes every key', ''),
    ('ask', r'^shred\b|^truncate\b.* (-s ?0|--size[= ]0)\b|^clear-content\b', 'empties files', ''),
    ('ask', r'^robocopy\b.* /(mir|purge)\b|^rsync\b.* --delete', 'deletes files at the destination that are not in the source', 'the same command with a dry run'),
    ('ask', r'^(powershell|pwsh)\b.* -e(c|nc|ncodedcommand)?\b ', 'runs an encoded command that cannot be read', 'the plain command'),
)]
HARMLESS = re.compile(r'(?<!\S)(--help|--dry-run(=\w+)?|-whatif)(?!\S)', re.I)


def program(word):
    name = re.split(r'[\\/]', word)[-1].lower()
    return name[:-4] if name.endswith('.exe') else name


def git(folder, *args):
    try:
        done = subprocess.run(['git', '-c', 'core.quotepath=off', '-C', str(folder), *args], capture_output=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.decode('utf-8', 'replace') if done.returncode == 0 else None


def listed(names, limit=5):
    names = list(names)
    return ', '.join(names[:limit]) + (f' and {len(names) - limit} more' if len(names) > limit else '')


def scrub(text):
    """The command without comments and output redirections; quoted text is kept."""
    return NOISE.sub(lambda m: ' ' if m['comment'] or m['redirect'] else m[0], text)


def split(text, backslash):
    """(words, separator after them). backslash: it escapes, as in Bash; in PowerShell and cmd it is part of a path."""
    lex = shlex.shlex(scrub(text), posix=True, punctuation_chars=SEPARATORS)
    lex.whitespace, lex.whitespace_split, lex.commenters = ' \t\r', True, ''
    if not backslash:
        lex.escape = ''
    words = []
    for token in lex:
        if token and (all(c in SEPARATORS for c in token) or token in ('{', '}')):
            yield words, token
            words = []
        else:
            words.append(token)
    yield words, ''


class Reader:
    """Reads one command line. cwd follows `cd`; None means it is not known."""

    def __init__(self, root, cwd, backslash):
        self.root, self.cwd, self.backslash, self.found = Path(root), cwd, backslash, []

    def add(self, level, what, lost='', instead=''):
        self.found.append(Finding(level, what, lost, instead))

    # ---------- paths ----------

    def locate(self, word):
        """(path, everything inside it only, still has a pattern), or None when the path cannot be known."""
        home = Path.home().as_posix()
        word = re.sub(r'^~(?=$|[/\\])|\$\{?HOME\}?|\$env:(USERPROFILE|HOME)|%USERPROFILE%', lambda _: home, word, flags=re.I)
        if self.cwd is not None:
            word = re.sub(r'\$\{?PWD\}?|%CD%', lambda _: self.cwd.as_posix(), word, flags=re.I)
        if re.search(r'[$`]|%\w+%', word):
            return None
        if WINDOWS or not self.backslash:
            word = word.replace('\\', '/')
        if WINDOWS:
            word = re.sub(r'^/([a-zA-Z])(?=/|$)', r'\1:', word)
            word = word + '/' if re.fullmatch(r'[a-zA-Z]:', word) else word
        inside, parts = False, word.split('/')
        while parts and '*' in parts[-1] and re.fullmatch(r'[*.?!\[\]^{},]+', parts[-1]):
            parts, inside = parts[:-1], True
        word = '/'.join(parts) if parts else '.'
        word = word or '/'
        if not os.path.isabs(word) and not word.startswith('/'):
            if self.cwd is None:
                return None
            word = (self.cwd / word).as_posix()
        return Path(os.path.normpath(word)), inside, bool(re.search(r'[*?\[]', word))

    def precious(self, path):
        """What makes this folder untouchable, or None."""
        same = lambda a, b: os.path.normcase(str(a)) == os.path.normcase(str(b))
        above = lambda a, b: same(a, b) or any(same(a, p) for p in Path(b).parents)
        text = path.as_posix()
        if path == path.parent or text == '/':
            return 'the whole disk'
        if above(path, Path.home()):
            return 'the home folder'
        if above(path, self.root):
            return 'the whole project'
        if path.name.lower() == '.git':
            return 'the git history'
        if text.lower() in SYSTEM or (len(path.parts) == 2 and path.name.lower() in WINDOWS_SYSTEM):
            return 'a system folder'
        return None

    def rebuilt(self, path):
        """True for a temp folder or one that a build creates again."""
        inside = os.path.normcase(str(path)).startswith(os.path.normcase(str(self.root)) + os.sep)
        if not inside:
            if os.path.normcase(str(path)) == os.path.normcase(str(self.root)):
                return False
            temp = [Path(tempfile.gettempdir()), Path('/tmp'), Path('/var/tmp')]
            return any(os.path.normcase(str(path)).startswith(os.path.normcase(str(t)) + os.sep) for t in temp)
        name = path.name.lower()
        return name in CACHES or name in BUILDS and git(self.root, 'check-ignore', '-q', str(path)) is not None

    def contents(self, path):
        if not path.is_dir():
            return f'{path.as_posix()}'
        count = 0
        for _, folders, files in os.walk(path):
            count += len(files)
            if count > 2000:
                break
        status = git(path, 'status', '--porcelain', '-uall', '--', '.')
        text = f'{path.as_posix()}: {"more than 2000" if count > 2000 else count} files'
        if status is None:
            return text + ', and git has no copy'
        lines = [line for line in status.splitlines() if line]
        return text + (f', {len(lines)} of them not committed' if lines else ', all committed or ignored')

    # ---------- commands ----------

    def text(self, text):
        """A whole command line."""
        self.data(text)
        for start, body in [(text[:m.start()], m[4]) for m in HEREDOC.finditer(text)]:
            line = re.split(r'[\n;&|(]', start)[-1].split()
            if line and program(line[0]) in SHELLS:
                self.text(body)
        text = HERE_STRING.sub('""', HEREDOC.sub(lambda m: m[3] + '\n', text))
        if re.search(r'>\s*(/dev/(sd|hd|nvme|disk)|\\\\\.\\physicaldrive)', text, re.I):
            self.add('deny', 'writes over a disk')
        folders, piped = [], False
        for words, separator in split(text, self.backslash):
            if words:
                self.words(words, piped)
            piped = separator.strip() == '|'
            for char in separator:
                if char == '(':
                    folders.append(self.cwd)
                elif char == ')' and folders:
                    self.cwd = folders.pop()

    def nested(self, text, backslash, cwd):
        """A command inside another one: its own `cd` does not leak out."""
        inner = Reader(self.root, cwd, backslash)
        inner.text(text)
        self.found += inner.found

    def words(self, words, piped=False):
        while words:
            if re.match(r'^[A-Za-z_]\w*=', words[0]):
                words = words[1:]
            elif program(words[0]) in LEADERS:
                words = words[1:]
                while words and words[0].startswith('-'):
                    words = words[1:]
            elif len(words) > 2 and (program(words[0]), words[1]) in RUNNERS:
                words = words[2:]
            else:
                break
        if not words:
            return
        name, rest = program(words[0]), words[1:]
        if name in CHANGE_FOLDER:
            target = next((w for w in rest if not w.startswith('-')), None)
            place = self.locate(target) if target else None
            self.cwd = place[0] if place else None
        elif name in REMOVERS:
            self.remove(name, rest, piped)
        elif name == 'eval':
            self.nested(' '.join(rest), self.backslash, self.cwd)
        elif name == 'git':
            self.git(rest)
        elif name == 'find':
            self.find(rest)
        elif name == 'xargs':
            at = next((i for i, w in enumerate(rest) if program(w) in REMOVERS), None)
            if at is not None:
                self.remove(program(rest[at]), rest[at + 1:], True)
        elif name in SHELLS:
            at = next((i for i, w in enumerate(rest) if re.fullmatch(r'-\w*c', w)), None)
            if at is not None and at + 1 < len(rest):
                self.nested(rest[at + 1], True, self.cwd)
        elif name in POWERSHELLS or name == 'cmd':
            flag = r'/[ck]' if name == 'cmd' else r'-c(ommand)?'
            at = next((i for i, w in enumerate(rest) if re.fullmatch(flag, w, re.I)), None)
            if at is not None:
                self.nested(' '.join(rest[at + 1:]), False, self.cwd)
        elif name in ('ssh', 'wsl') or name in ('docker', 'podman', 'kubectl', 'docker-compose') and {'exec', 'run'} & set(rest):
            for i, word in enumerate(rest):
                if ' ' in word:
                    self.nested(word, True, None)
                elif program(word) in REMOVERS:
                    self.elsewhere(rest[i:])
                    break
                elif program(word) in SHELLS:
                    self.words(rest[i:])
                    break
        line = ' '.join([name, *rest])
        for level, pattern, what, instead in RULES:
            if pattern.search(line) and not HARMLESS.search(line):
                self.add(level, what, line[:160], instead)
                break

    def elsewhere(self, words):
        inner = Reader(self.root, None, True)
        inner.remove(program(words[0]), words[1:], False)
        self.found += inner.found

    def data(self, text):
        """SQL can be an argument, a heredoc or piped in, so the whole line is read when a database client is in it."""
        if not any(program(w) in SQL_CLIENTS for w in re.split(r'[\s;&|()\'"]+', text) if w):
            return
        if re.search(r'\bDROP\s+DATABASE\b|\bdropDatabase\s*\(', text, re.I):
            self.add('deny', 'deletes a database', '', 'back it up, then the user deletes it')
        dropped = re.findall(r'\b(?:DROP\s+(?:TABLE|SCHEMA)|TRUNCATE(?:\s+TABLE)?)\s+(?:IF\s+EXISTS\s+)?([\w."\[\]#]+)', text, re.I)
        if dropped:
            self.add('ask', 'deletes tables or all their rows', listed(dropped), 'back up the table, or a migration that can be undone')
        for verb, pattern in (('deletes', r'\bDELETE\s+FROM\s+([\w."\[\]#]+)([^;]*)'), ('changes', r'\bUPDATE\s+([\w."\[\]#]+)\s+SET\b([^;]*)')):
            for table, tail in re.findall(pattern, text, re.I):
                if not re.search(r'\bWHERE\b', tail, re.I):
                    self.add('ask', f'{verb} every row, because there is no WHERE', table, 'add a WHERE, and count the rows with SELECT first')

    def remove(self, name, words, piped):
        recursive, targets, i = False, [], 0
        options = ('-force', '-erroraction', '-verbose', '-confirm', '-exclude', '-include', '-filter', '-path', '-literalpath')
        while i < len(words):
            word = words[i]
            low = word.lower().split(':')[0]
            named = next((o for o in options if len(low) > 2 and o.startswith(low)), None) if name != 'rmdir' else None
            if low == '-whatif':
                return
            if word == '--':
                targets += words[i + 1:]
                break
            if len(low) > 1 and '-recurse'.startswith(low) or low == '--recursive':
                recursive = True
            elif named in ('-path', '-literalpath') and i + 1 < len(words):
                i += 1
                targets.append(words[i])
            elif named in ('-erroraction', '-exclude', '-include', '-filter') or low == '-ea':
                i += 1
            elif named:
                pass
            elif re.fullmatch(r'-\w+', word):
                recursive = recursive or name == 'rm' and bool(set(word) & set('rR'))
            elif name in ('rd', 'rmdir', 'del', 'erase') and re.fullmatch(r'/\w', word):
                recursive = recursive or low == '/s'
            elif not word.startswith('--'):
                targets.append(word)
            i += 1
        if not self.backslash:  # PowerShell takes a list: Remove-Item a, b
            targets = [t for each in targets for t in each.split(',') if t]
        targets = [t for t in targets if t not in ('{}', '\\')]  # find and xargs put the names there
        plain = []
        for target in targets:
            place = self.locate(target)
            if place is None:
                if recursive:
                    self.add('ask', 'deletes a folder whose path is not known in advance', target,
                             'write the real path, so it can be checked')
                continue
            path, inside, pattern = place
            precious = None if pattern else self.precious(path)
            if precious and (recursive or inside):
                self.add('deny', f'deletes {precious}', path.as_posix(), 'delete only the exact files that are not needed')
            elif recursive and (pattern or not self.rebuilt(path)):
                self.add('ask', 'deletes a folder' if not pattern else 'deletes everything that matches',
                         self.contents(path) if not pattern else path.as_posix(), 'move it out of the way, or git rm so it can come back')
            elif not recursive and (inside or pattern) and not self.rebuilt(path if inside else path.parent):
                matches = [m for m in glob.glob(str(path / '*') if inside else str(path)) if os.path.isfile(m)]
                plain += matches if not JUNK.fullmatch(Path(target).name) else []
            elif not recursive and not self.rebuilt(path):
                plain.append(path.as_posix())
        if len(plain) > MANY:
            self.add('ask', f'deletes {len(plain)} files', listed(Path(p).name for p in plain), 'delete only the ones that are not needed')
        if piped and not targets:
            self.add('ask', 'deletes whatever the command before it lists', '', 'look at the list first')

    def find(self, words):
        text = ' '.join(words)
        removes = '-delete' in words or any(w in ('-exec', '-execdir', '-ok') and program(n) in REMOVERS for w, n in zip(words, words[1:]))
        if not removes:
            return
        names = [n for w, n in zip(words, words[1:]) if w in ('-name', '-iname')]
        start = words[0] if words and not words[0].startswith('-') else '.'
        place = self.locate(start)
        if place and self.precious(place[0]) and self.precious(place[0]) != 'the whole project':
            self.add('deny', f'searches {self.precious(place[0])} and deletes what it finds', text[:160], 'search only the project')
        elif not names or not all(JUNK.fullmatch(n) for n in names):
            if not (place and self.rebuilt(place[0])):
                self.add('ask', 'deletes every file that find lists', text[:160], 'the same command without the delete, to see the list')

    # ---------- git ----------

    def git(self, words):
        folder, i = self.cwd, 0
        while i < len(words) and words[i].startswith('-'):
            if words[i] == '-C' and i + 1 < len(words):
                place = self.locate(words[i + 1])
                folder = place[0] if place else None
            i += 2 if words[i] in ('-C', '-c', '--git-dir', '--work-tree', '--namespace', '--config-env') else 1
        if i >= len(words):
            return
        action, words = words[i], words[i + 1:]
        after = words[words.index('--') + 1:] if '--' in words else []
        before = words[:words.index('--')] if '--' in words else words
        flags = [w for w in before if w.startswith('-')]
        names = [w for w in before if not w.startswith('-')]
        short = {c for w in flags if re.fullmatch(r'-[A-Za-z]+', w) for c in w[1:]}
        long = {w.split('=')[0] for w in flags if w.startswith('--')}
        handler = getattr(self, 'git_' + action.replace('-', '_'), None)
        if handler and not {'--help', '--dry-run'} & long:
            handler(folder, short, long, names, after, flags)

    def dirty(self, folder, *paths):
        """Changed tracked files, or None outside a repository or when the folder is not known."""
        status = git(folder, 'status', '--porcelain', '-uno', *(['--', *paths] if paths else [])) if folder else None
        return None if status is None else [line[3:] for line in status.splitlines() if line]

    def discard(self, folder, *paths):
        changed = self.dirty(folder, *paths)
        if changed or folder is None:
            self.add('ask', 'throws away changes that are not committed', listed(changed or []), 'git stash, so they can come back')

    def git_push(self, folder, short, long, names, after, flags):
        names = names + after
        if '--force' in long or 'f' in short or '--mirror' in long or any(n.startswith('+') for n in names):
            self.add('deny', "overwrites the remote branch, including other people's commits", '', FORCE_PUSH)
        elif '--force-with-lease' in long:
            self.add('ask', 'rewrites the history of the remote branch', ' '.join(names), 'a new commit and a plain push')
        elif '--delete' in long or 'd' in short or any(n.startswith(':') for n in names[1:]):
            self.add('ask', 'deletes a branch or tag on the remote', ' '.join(names), '')

    def git_reset(self, folder, short, long, names, after, flags):
        if '--hard' not in long:
            return
        changed, commits = self.dirty(folder), None
        if names and names[0] not in ('HEAD', '@') and folder:
            commits = (git(folder, 'rev-list', '--count', f'{names[0]}..HEAD') or '').strip()
        if changed == [] and commits in (None, '0'):
            return
        lost = [f'changes in {listed(changed)}'] if changed else []
        lost += [f'{commits} commits leave the branch'] if commits and commits != '0' else []
        self.add('ask', 'throws away changes that are not committed' if changed or changed is None else 'moves the branch back',
                 '; '.join(lost), 'git stash for the changes; git revert for commits')

    def git_clean(self, folder, short, long, names, after, flags):
        if not ('f' in short or '--force' in long) or 'n' in short or 'i' in short:
            return
        kept = ['-' + ''.join(c for c in w[1:] if c not in 'fq') if re.fullmatch(r'-[A-Za-z]+', w) else w
                for w in flags if w not in ('--force', '--quiet')]
        preview = git(folder, 'clean', '-n', *[w for w in kept if w != '-'], '--', *names, *after) if folder else None
        files = [line.split(' ', 2)[2] for line in (preview or '').splitlines() if line.startswith('Would remove ')]
        if files or preview is None:
            self.add('ask', 'deletes files that git has no copy of', listed(files), 'git clean -n, then delete the ones that are not needed')

    def git_branch(self, folder, short, long, names, after, flags):
        if not ('D' in short or ('d' in short or '--delete' in long) and ('f' in short or '--force' in long)):
            return
        lost = []
        for name in names:
            count = (git(folder, 'rev-list', '--count', name, '--not', 'HEAD') or '?').strip() if folder else '?'
            if count != '0':
                lost.append(f'{name}: {count} commits that are not merged here')
        if lost:
            self.add('ask', 'deletes a branch with work in it', listed(lost), 'git branch -d, which refuses to lose commits')

    def git_checkout(self, folder, short, long, names, after, flags):
        if 'b' in short or 'B' in short or '--orphan' in long:
            return
        if 'f' in short or '--force' in long:
            self.discard(folder)
        paths = after or [n for n in names if n == '.' or folder and (folder / n).exists()]
        if paths:
            self.discard(folder, *paths)

    def git_switch(self, folder, short, long, names, after, flags):
        if 'f' in short or long & {'--force', '--discard-changes'}:
            self.discard(folder)

    def git_restore(self, folder, short, long, names, after, flags):
        if ('S' in short or '--staged' in long) and not ('W' in short or '--worktree' in long):
            return
        self.discard(folder, *(after or [n for n in names if n == '.' or folder and (folder / n).exists() or '*' in n]))

    def git_stash(self, folder, short, long, names, after, flags):
        if names and names[0] in ('drop', 'clear'):
            self.add('ask', 'deletes stashed work', ' '.join(names), 'git stash branch, to keep it')

    def git_rm(self, folder, short, long, names, after, flags):
        if '--cached' not in long and ('f' in short or '--force' in long):
            self.discard(folder, *(after or names))

    def git_worktree(self, folder, short, long, names, after, flags):
        if names[:1] == ['remove'] and ('f' in short or '--force' in long):
            self.add('ask', 'deletes a worktree with its uncommitted changes', ' '.join(names[1:]), 'the same command without --force')

    def git_history(self, folder, short, long, names, after, flags):
        self.add('ask', 'rewrites or removes git history', '', 'a backup branch first')
    git_filter_branch = git_filter_repo = git_history

    def git_reflog(self, folder, short, long, names, after, flags):
        if names and names[0] in ('expire', 'delete'):
            self.git_history(folder, short, long, names, after, flags)

    def git_update_ref(self, folder, short, long, names, after, flags):
        if 'd' in short:
            self.git_history(folder, short, long, names, after, flags)

    def git_gc(self, folder, short, long, names, after, flags):
        if any(re.match(r'--prune=(now|all)', w) for w in flags):
            self.git_history(folder, short, long, names, after, flags)


def check(command, root, cwd=None, dialects=('bash',)):
    """Findings of one command line, worst first. dialects: 'bash' and 'powershell'; an unknown shell is read as both.
    Raises ValueError when no dialect can read the command."""
    found, failed = [], None
    for dialect in dialects:
        reader = Reader(root, Path(cwd) if cwd else Path(root), dialect == 'bash')
        try:
            reader.text(command)
        except ValueError as exc:
            failed = exc
        found += reader.found
    if failed and not found and len(dialects) == 1:
        raise failed
    return sorted(dict.fromkeys(found), key=lambda f: f.level != 'deny')


def message(found):
    lines = []
    for finding in found[:3]:
        lines.append(f'This {finding.what}.' + (f' Affected: {finding.lost}.' if finding.lost else '')
                     + (f' Safer: {finding.instead}.' if finding.instead else ''))
    return '\n'.join(lines)


def rewrite(before, after):
    """(lines that would go, lines there are) when a change removes more than half of a file, else None."""
    old = Counter(line.strip() for line in before.splitlines() if line.strip())
    total = sum(old.values())
    gone = sum((old - Counter(line.strip() for line in after.splitlines() if line.strip())).values())
    return (gone, total) if total > REWRITE and gone * 2 > total else None
