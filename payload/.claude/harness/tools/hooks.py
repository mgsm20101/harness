"""Hooks for the harness: Claude Code (.claude/harness/settings.harness.json) and
Antigravity (.claude/harness/hooks.antigravity.json, merged into .agents/hooks.json).

  guard          PreToolUse. Edit/Write/MultiEdit/NotebookEdit: the fact gate (one block per file set).
                 Bash/PowerShell: blocks git hook bypasses and records `hooks.py ack` calls.
                 Commands that destroy work are refused or need the user's approval (danger.py), and so does a
                 rewrite that removes more than half of a file.
                 The lean-ctx MCP tools that edit files or run commands are checked the same way.
  ack FILE...    Echoes which files the guard accepted for this session (the guard records them).
  session-title  UserPromptSubmit. Sets a custom title for Harness slash commands.
  session-start  SessionStart. Injects the latest handover, open run, failing checks and lessons.
  precompact     PreCompact. Writes .claude/harness/.state/checkpoint.json.
  probe          Any event of any agent. Records the field names and types of the input (no values except the
                 event and tool names) in .claude/harness/.state/probe.jsonl, to learn the format of an agent not supported yet.

With HARNESS_TRACE=1 each hook records when it last ran in .claude/harness/.state/hooks-seen.json; `validate.py --audit` shows it.

HARNESS_HOOKS=off turns every hook off. To turn off only the fact gate, set
"guard": {"exempt": ["**"]} in .claude/harness/checks.json.
Claude Code: only a deliberate block exits 2. Antigravity: the input is detected by its shape and a
block is exit 0 with {"decision": "deny"} on stdout; protected configs get "force_ask" and
`hooks.py ack` gets "auto_approve". Any unexpected error exits 0 with a warning (fail open).
"""
from pathlib import Path
import json
import os
import re
import shlex
import sys
import time
# hashlib, subprocess, tempfile and unicodedata are imported where they are used: a hook runs on every tool call.

GATED = set('.py .js .jsx .ts .tsx .mjs .cjs .cs .java .kt .go .rs .rb .php .swift .c .h .cpp .hpp .sql .sh .ps1 '
            '.vue .svelte .dart .scala .ipynb'.split())
DEFAULT_EXEMPT = ['**/test/**', '**/tests/**', '**/__tests__/**', '**/*.test.*', '**/*_test.*', '**/test_*.py',
                  '**/__snapshots__/**', '**/generated/**', '**/dist/**', '**/build/**']
# Files that are rewritten as a whole by design, so a large change in them is not asked about.
REWRITTEN = re.compile(r'(^|/)(package-lock\.json|[\w.-]+\.lock|pnpm-lock\.yaml|STATUS\.md|PROJECT-MAP\.md|[\w.-]+\.min\.\w+)$', re.I)
NEVER_GATED = ('docs/.records/', '.claude/harness/.state/')
STATE = '.claude/harness/.state/guard-state.json'
LOCK = '.claude/harness/.state/guard-state.lock'
CHECKPOINT = '.claude/harness/.state/checkpoint.json'
SEEN = '.claude/harness/.state/hooks-seen.json'
PROBE = '.claude/harness/.state/probe.jsonl'
PROBE_CAP = 200_000  # bytes
EVENT_NAMES = {'guard': 'PreToolUse', 'session-start': 'SessionStart', 'precompact': 'PreCompact'}
MAX_SET = 15
CONTEXT_CAP = 2000
WEEK = 7 * 24 * 3600
LAUNCHERS = {'python', 'python3', 'py'}
SEPARATORS = ';&|()<>\n'
EDIT_TOOLS = {'Edit', 'Write', 'MultiEdit', 'NotebookEdit'}
SHELL_TOOLS = {'Bash', 'PowerShell'}
# Antigravity tool -> (Claude tool, argument -> Claude argument). Antigravity docs, "Hooks".
ANTIGRAVITY = {'edit_file': ('Edit', 'Path', 'file_path'), 'write_file': ('Write', 'Path', 'file_path'),
               'run_command': ('Bash', 'CommandLine', 'command')}
# lean-ctx MCP tools that replace the native edit and shell tools; the matcher in settings.harness.json lists them.
LEAN_CTX = re.compile(r'mcp__.*lean-ctx__(\w+)')
LEAN_CTX_SHELL = {'ctx_shell': 'command', 'shell': 'command', 'ctx_execute': 'code'}
LEAN_CTX_REFACTOR = {'rename', 'move', 'safe_delete', 'inline'}  # its other actions only read
# Edits that need the user's approval. Claude Code: the ask rules in settings.harness.json (kept equal by a test).
PROTECTED = ['**/.eslintrc*', '**/eslint.config.*', '**/.prettierrc*', '**/ruff.toml', '**/.flake8', '**/mypy.ini',
             '.claude/harness/checks.json', '.claude/settings*.json', '.agents/hooks.json', '.claude/harness/tools/**']
AGY = False  # True while answering an Antigravity hook


# ---------- shared ----------

def warn(message):
    print(f'harness hook: {message}', file=sys.stderr)


def emit(data):
    print(json.dumps(data, ensure_ascii=False))


def block(message):
    """Refuse the tool call and tell the agent why."""
    if AGY:
        emit({'decision': 'deny', 'reason': message})
        return 0
    print(message, file=sys.stderr)
    return 2


def ask_user(reason):
    """Let the user decide on this call."""
    emit({'decision': 'force_ask', 'reason': reason} if AGY else {'hookSpecificOutput': {
        'hookEventName': 'PreToolUse', 'permissionDecision': 'ask', 'permissionDecisionReason': reason}})


def danger():
    """danger.py from this folder, loaded only for the calls that need it."""
    folder = str(Path(__file__).resolve().parent)
    if folder not in sys.path:
        sys.path.insert(0, folder)
    import danger as loaded
    return loaded


def is_antigravity(event):
    return any(k in event for k in ('toolCall', 'conversationId', 'hookEventName'))


def from_antigravity(event):
    """Antigravity hook input -> the Claude Code shape the rest of this file reads."""
    call = event.get('toolCall') if isinstance(event.get('toolCall'), dict) else {}
    args = call.get('args') if isinstance(call.get('args'), dict) else {}
    tool, arg, name = ANTIGRAVITY.get(call.get('name'), (call.get('name'), None, None))
    conversation, root_conversation = event.get('conversationId'), event.get('rootConversationId')
    workspaces = [w for w in event.get('workspacePaths') or [] if isinstance(w, str) and w]
    cwd = event.get('cwd') or (workspaces[0] if workspaces else '')
    target = args.get(arg) if arg else None
    if name == 'file_path' and isinstance(target, str) and Path(target).is_absolute():
        inside = [w for w in workspaces if Path(target).resolve().is_relative_to(Path(w).resolve())]
        if inside:
            cwd = max(inside, key=len)
    return {'tool_name': tool, 'tool_input': {name: target} if name else {},
            'session_id': root_conversation or conversation, 'cwd': cwd,
            'agent_id': conversation if root_conversation and root_conversation != conversation else None,
            'source': 'startup'}


def from_lean_ctx(event):
    """A lean-ctx MCP call -> the Claude Code shape; any other event is returned unchanged."""
    match = LEAN_CTX.fullmatch(str(event.get('tool_name')))
    if not match:
        return event
    name, data = match.group(1), event.get('tool_input')
    data = data if isinstance(data, dict) else {}
    if name == 'ctx_call':  # runs another lean-ctx tool by name
        name, data = data.get('name'), data.get('arguments')
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except ValueError:
                data = {}
        data = data if isinstance(data, dict) else {}
    if name in LEAN_CTX_SHELL:
        return {**event, 'tool_name': 'Bash', 'tool_input': {'command': data.get(LEAN_CTX_SHELL[name]), 'cwd': data.get('cwd')}}
    if name in ('ctx_patch', 'ctx_edit') or name == 'ctx_refactor' and data.get('action') in LEAN_CTX_REFACTOR:
        ops = data.get('ops') if isinstance(data.get('ops'), list) else []
        paths = [d.get('path') for d in [data, *ops] if isinstance(d, dict)]
        return {**event, 'tool_name': 'Write' if data.get('op') == 'create' else 'Edit', 'lean_ctx': True,
                'tool_input': {'file_paths': [p for p in paths if isinstance(p, str) and p],
                               **{k: data[k] for k in ('content', 'old_string', 'new_string') if isinstance(data.get(k), str)}}}
    return event


def edit_targets(event):
    """Every path one edit call names; a lean-ctx batch can name several."""
    data = event.get('tool_input') if isinstance(event.get('tool_input'), dict) else {}
    paths = data.get('file_paths') or [data.get('notebook_path') or data.get('file_path')]
    return [p for p in paths if isinstance(p, str) and p]


def project_root(event):
    return Path(os.environ.get('CLAUDE_PROJECT_DIR') or event.get('cwd') or '.').resolve()


def file_key(root, path):
    """Path relative to root, POSIX, lowercased on Windows; None outside root."""
    p = Path(path)
    if not p.is_absolute():
        p = root / p
    full, base = os.path.normcase(str(p.resolve())), os.path.normcase(str(root))
    if not full.startswith(base.rstrip(os.sep) + os.sep):
        return None
    return full[len(base.rstrip(os.sep)) + 1:].replace(os.sep, '/')


def glob_regex(pattern):
    """`**/` = zero or more folders, bare `**` = anything, `*` = within a folder, `?` = one character."""
    out, i = '', 0
    while i < len(pattern):
        if pattern.startswith('**/', i):
            out, i = out + '(?:.*/)?', i + 3
        elif pattern.startswith('**', i):
            out, i = out + '.*', i + 2
        elif pattern[i] == '*':
            out, i = out + '[^/]*', i + 1
        elif pattern[i] == '?':
            out, i = out + '[^/]', i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + r'\Z', re.IGNORECASE if os.name == 'nt' else 0)


def glob_match(pattern, key):
    return bool(glob_regex(pattern).match(key))


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def exempt_globs(root):
    data = read_json(root / '.claude/harness/checks.json', {})
    guard = data.get('guard') if isinstance(data, dict) else None
    globs = guard.get('exempt') if isinstance(guard, dict) else None
    if not isinstance(globs, list) or not all(isinstance(g, str) for g in globs):
        globs = DEFAULT_EXEMPT
    return [glob_regex(g) for g in globs]


def is_gated(key, exempt):
    return (Path(key).suffix.lower() in GATED and not key.startswith(NEVER_GATED)
            and not any(rx.match(key) for rx in exempt))


def git(root, *args, timeout=2):
    import subprocess
    try:
        proc = subprocess.run(['git', '-C', str(root), *args], capture_output=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout if proc.returncode == 0 else None


def changed_files(root, timeout=2):
    """Changed and untracked files under root, as keys. Empty outside git or on a git error."""
    top = git(root, 'rev-parse', '--show-toplevel', timeout=timeout)
    status = git(root, 'status', '--porcelain', '-z', '-uall', timeout=timeout)
    if top is None or status is None:
        return []
    toplevel = Path(top.decode('utf-8', 'replace').strip())
    entries, keys, i = status.decode('utf-8', 'replace').split('\0'), [], 0
    while i < len(entries):
        entry, i = entries[i], i + 1
        if len(entry) < 4:
            continue
        code, path = entry[:2], entry[3:]
        if code[0] in 'RC':
            i += 1  # the next entry is the original path
        if 'D' in code:
            continue
        key = file_key(root, toplevel / path)
        if key and key not in keys:
            keys.append(key)
    return keys


# ---------- state (read-merge-write under a lock) ----------

def read_state(root):
    state = read_json(root / STATE, {})
    return state if isinstance(state, dict) and isinstance(state.get('sessions'), dict) else {'sessions': {}}


def session_bucket(state, sid):
    bucket = state['sessions'].setdefault(sid, {})
    if not isinstance(bucket.get('keys'), list):
        bucket['keys'] = []
    bucket['t'] = time.time()
    return bucket


def update_state(root, change):
    """Run change(state) under .claude/harness/.state/guard-state.lock and save. None if the lock or write fails (fail open)."""
    path, lock = root / STATE, root / LOCK
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    deadline = time.time() + 1.0
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > 10:
                    lock.unlink()  # stale lock from a killed process
                    continue
            except OSError:
                pass
            if time.time() > deadline:
                return None
            time.sleep(0.1)
        except OSError:
            return None
    try:
        state = read_state(root)
        result = change(state)
        now = time.time()
        state['sessions'] = {s: b for s, b in state['sessions'].items()
                             if isinstance(b, dict) and now - b.get('t', 0) < WEEK}
        tmp = path.with_name(f'{path.name}.{os.getpid()}.tmp')
        tmp.write_text(json.dumps(state), encoding='utf-8')
        try:
            os.replace(tmp, path)
        except PermissionError:
            time.sleep(0.1)
            os.replace(tmp, path)
        return result
    except OSError:
        return None
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


# ---------- guard: fact gate ----------

def gate_message(files, new_file, subagent, first):
    source = 'your delegated brief' if subagent else "the user's instruction (or your delegated brief)"
    if new_file:
        one, two = 'who will call it', 'that no existing file already serves this purpose'
    else:
        one, two = 'who imports or uses it', 'which public functions or classes change'
    lines = [f'Harness fact gate: before editing {"this file" if len(files) == 1 else f"these {len(files)} files"}, '
             'reply with 4 short lines covering all of them:',
             f'1. {one};', f'2. {two};', '3. the data format, if any (synthetic values only);',
             f'4. {source}, quoted.', 'If instructed to stop on denial or limited to one attempt, report this denial and stop. '
             'Do not retry, acknowledge or delegate in that case. Otherwise retry only within scope. Files:']
    lines += [f'- {f}' for f in files]
    if first:
        lines.append('For files you will touch that are not changed yet: give their facts too, then run '
                     '`python .claude/harness/tools/hooks.py ack <file> ...` once.')
    return '\n'.join(lines)


def gate(root, event):
    if not isinstance(event.get('tool_input') or {}, dict):
        raise TypeError('tool_input is not an object')  # main() warns and allows
    keys = list(dict.fromkeys(k for k in (file_key(root, t) for t in edit_targets(event)) if k))
    # The Edit(...) ask rules do not reach Antigravity or MCP tools, so the hook asks for those.
    ask = [k for k in keys if any(glob_match(g, k) for g in PROTECTED)] if AGY or event.get('lean_ctx') else []
    code = fact_gate(root, event, [k for k in keys if k not in ask])
    if code:
        return code
    reasons = [f'{", ".join(ask)} is a protected config or harness file; the user approves this edit.'] if ask else []
    lost = drastic(root, event, keys)
    if lost:
        reasons.append(f'this change removes {lost[0]} of the {lost[1]} lines in {keys[0]}. If they are still needed, '
                       'edit only the part that must change.')
    if reasons:
        ask_user('Harness: ' + ' Also, '.join(reasons))
    return 0


def drastic(root, event, keys):
    """(lines removed, lines before) when one call would remove more than half of a file."""
    data = event.get('tool_input') or {}
    if len(keys) != 1 or keys[0].startswith(NEVER_GATED) or REWRITTEN.search(keys[0]):
        return None
    path = root / keys[0]
    try:
        if not path.is_file() or path.stat().st_size > 2_000_000:
            return None
        before = after = path.read_bytes().decode('utf-8').replace('\r\n', '\n')
    except (OSError, UnicodeDecodeError):
        return None
    edits = data.get('edits') if isinstance(data.get('edits'), list) else [data]
    if event.get('tool_name') == 'Write' and isinstance(data.get('content'), str):
        after = data['content']
    else:
        for item in edits:
            old, new = (item.get('old_string'), item.get('new_string')) if isinstance(item, dict) else (None, None)
            if isinstance(old, str) and old and isinstance(new, str):
                after = after.replace(old.replace('\r\n', '\n'), new, -1 if item.get('replace_all') else 1)
    return danger().rewrite(before, after)


def fact_gate(root, event, keys):
    exempt = exempt_globs(root)
    keys = [k for k in keys if is_gated(k, exempt)]
    sid = str(event.get('session_id') or '_nosession')
    if set(keys) <= set(read_state(root)['sessions'].get(sid, {}).get('keys', [])):
        return 0  # fast path, no lock
    others = [k for k in changed_files(root) if k not in keys and is_gated(k, exempt)]

    def decide(state):
        bucket = session_bucket(state, sid)
        known = set(bucket['keys'])
        todo = [k for k in keys if k not in known]
        if not todo:
            return None
        pending = bucket.get('pending') or []
        if set(todo) <= set(pending):  # the retry: the facts were given for the whole set
            bucket['keys'] = sorted(known | set(pending))
            bucket['pending'] = []
            return None
        files = todo + [k for k in others if k not in known][:max(0, MAX_SET - len(todo))]
        bucket['pending'] = files
        bucket['blocks'] = bucket.get('blocks', 0) + 1
        return files, bucket['blocks'] == 1

    result = update_state(root, decide)
    if not result:
        return 0
    files, first = result
    new_file = event.get('tool_name') == 'Write' and not (root / files[0]).exists()
    subagent = bool(event.get('agent_id') or event.get('agent_type'))
    return block(gate_message(files, new_file, subagent, first))


# ---------- guard: shell commands ----------

def segments(command, posix):
    lex = shlex.shlex(command, posix=posix, punctuation_chars=SEPARATORS)
    lex.whitespace = ' \t\r'
    lex.whitespace_split = True
    lex.commenters = ''  # a # inside a word is not a comment, and shlex would drop the rest of the line
    current = []
    for token in lex:
        if token and all(c in SEPARATORS for c in token):
            if current:
                yield current
            current = []
        else:
            current.append(token)
    if current:
        yield current


def program(word):
    name = re.split(r'[\\/]', word)[-1].lower()
    return name[:-4] if name.endswith('.exe') else name


def ack_args(command):
    """File arguments of every `<python> .../.claude/harness/tools/hooks.py ack ...` segment; backslashes kept."""
    found = []
    try:
        for words in segments(command, posix=False):
            if (len(words) >= 3 and program(words[0]) in LAUNCHERS
                    and words[1].strip('"\'').replace('\\', '/').endswith('.claude/harness/tools/hooks.py')
                    and words[2] == 'ack'):
                found += [w.strip('"\'') for w in words[3:]]
    except ValueError:
        return []
    return found


def check_ack(root, paths):
    """Split into accepted keys and rejected (path, reason)."""
    accepted, rejected = [], []
    for p in paths:
        p = p.replace('\\', '/')  # agents on Windows often write backslash paths
        if any(c in p for c in '*?['):
            rejected.append((p, 'glob characters are not allowed; list files'))
            continue
        key = file_key(root, p)
        if key is None:
            rejected.append((p, 'outside the project'))
        elif (root / key).is_dir():
            rejected.append((p, 'a folder; list files'))
        else:
            accepted.append(key)
    return accepted, rejected


GIT_GLOBAL_VALUE = {'-C', '-c', '--git-dir', '--work-tree', '--namespace', '--config-env', '--super-prefix'}
COMMIT_SHORT_VALUE = set('mFCct')   # the value is attached or the next word
SHORT_ATTACHED_ONLY = set('uS')     # an optional value, attached only
LONG_VALUE = {'--author', '--date', '--trailer', '--message', '--file', '--template', '--reuse-message',
              '--reedit-message', '--cleanup', '--fixup', '--squash', '--pathspec-from-file', '--repo',
              '--receive-pack', '--exec', '--push-option'}
LEADERS = {'sudo', 'command', 'env', 'exec', 'nohup', 'time'}


def hooks_path_override(value):
    return value.lower().startswith('core.hookspath')


def git_bypass(words):
    """Reason string if this command segment bypasses git hooks, else None."""
    i = 0
    while i < len(words) and (words[i] in LEADERS or re.match(r'^[A-Za-z_]\w*=', words[i])):
        i += 1
    if i >= len(words) or program(words[i]) != 'git':
        return None
    i += 1
    while i < len(words) and words[i].startswith('-'):  # git's global options
        word = words[i]
        name, _, attached = word.partition('=')
        if name in ('-c', '--config-env'):
            value = attached if attached else (words[i + 1] if i + 1 < len(words) else '')
            if hooks_path_override(value):
                return 'core.hooksPath override'
        elif word.startswith('-c') and len(word) > 2 and hooks_path_override(word[2:]):
            return 'core.hooksPath override'
        i += 2 if word in GIT_GLOBAL_VALUE else 1  # `-C dir`, `--git-dir dir`; `--git-dir=dir` is one word
    if i >= len(words) or words[i] not in ('commit', 'push'):
        return None
    sub, i = words[i], i + 1
    while i < len(words):
        word = words[i]
        if word == '--':
            break
        if word.startswith('--'):
            name = word.split('=', 1)[0]
            rest = name[2:]
            if len(rest) >= 4 and 'no-verify'.startswith(rest):
                return word
            i += 2 if name in LONG_VALUE and '=' not in word else 1
            continue
        if word.startswith('-') and len(word) > 1:
            skip_next = False
            for pos, ch in enumerate(word[1:], 1):
                if ch == 'n' and sub == 'commit':
                    return word
                if ch in COMMIT_SHORT_VALUE and sub == 'commit':
                    skip_next = pos == len(word) - 1  # no attached value: the next word is the value
                    break
                if ch in SHORT_ATTACHED_ONLY and sub == 'commit':
                    break
            i += 2 if skip_next else 1
            continue
        i += 1
    return None


def shell(root, event):
    command = (event.get('tool_input') or {}).get('command')
    if not isinstance(command, str) or not command:
        return 0
    risk = danger()
    try:
        for words in segments(risk.scrub(command), posix=True):
            reason = git_bypass(words)
            if reason:
                return block(f'Harness: bypassing git hooks is not allowed ({reason}). Fix what the hook reports '
                             'instead. If this block is wrong, ask the user; they can turn the harness hooks off '
                             '(see .claude/harness/GUIDE.en.md).')
    except ValueError as exc:
        warn(f'could not parse the command ({exc}); not checked')
    paths = ack_args(command)
    if paths:
        accepted, _ = check_ack(root, paths)
        sid = str(event.get('session_id') or '_nosession')

        def record(state):
            bucket = session_bucket(state, sid)
            bucket['keys'] = sorted(set(bucket['keys']) | set(accepted))
        if accepted:
            update_state(root, record)
    found = destructive(root, event, command, risk)
    if found and found[0].level == 'deny':
        return block('Harness: refused, this cannot be undone. ' + risk.message(found)
                     + '\nDo not look for another way to do the same thing. If it is really needed, the user runs it.')
    if found:
        ask_user('Harness: ' + risk.message(found))
    elif paths:
        if AGY:
            emit({'decision': 'auto_approve', 'reason': 'Harness: acknowledging files for the fact gate.'})
    return 0


def destructive(root, event, command, risk):
    cwd = root / (event.get('tool_input') or {}).get('cwd') if (event.get('tool_input') or {}).get('cwd') else event.get('cwd')
    # Antigravity does not say which shell it uses.
    dialects = ('powershell',) if event.get('tool_name') == 'PowerShell' else ('bash', 'powershell') if AGY and os.name == 'nt' else ('bash',)
    try:
        return risk.check(command, root, cwd, dialects)
    except ValueError as exc:
        warn(f'could not parse the command ({exc}); not checked for damage')
        return []


def guard(root, event):
    tool = event.get('tool_name')
    if tool in EDIT_TOOLS:
        return gate(root, event)
    if tool in SHELL_TOOLS:
        return shell(root, event)
    return 0


# ---------- session memory ----------

def section(text, heading, limit=300):
    match = re.search(rf'^##\s+{re.escape(heading)}[^\n]*\n(.*?)(?=^##\s|\Z)', text, re.M | re.S | re.I)
    if not match:
        return ''
    body = ' '.join(line.strip() for line in match.group(1).splitlines() if line.strip())
    return body[:limit]


def select_session(root, event):
    registry = read_json(root / 'docs/.records/registry.json', {})
    records = registry.get('artifacts') if isinstance(registry, dict) else None
    sessions = [a for a in records or [] if isinstance(a, dict) and a.get('kind') == 'session'
                and a.get('lifecycle', 'current') == 'current' and isinstance(a.get('path'), str)]
    scoped = [record for record in sessions if record.get('workspace')]
    if scoped:
        import subprocess
        try:
            branch = subprocess.check_output(['git','branch','--show-current'], cwd=root, text=True,
                                             stderr=subprocess.DEVNULL, timeout=5).strip()
        except (OSError, subprocess.SubprocessError):
            branch = ''
        candidates = [record for record in scoped
                      if isinstance(record['workspace'], str) and Path(record['workspace']).resolve() == root
                      and (not record.get('branch') or record['branch'] == branch)]
        exact = [record for record in candidates
                 if event.get('session_id') and record.get('session_id') == event['session_id']]
        choices = exact or candidates
        if len(choices) == 1:
            return choices[0], [], True
        return None, sorted({str(record.get('task') or record.get('id')) for record in choices}), True
    if not sessions:
        return None, [], False
    number = lambda a: int(re.sub(r'\D', '', str(a.get('id'))) or 0)
    return max(sessions, key=lambda a: (str(a.get('updated', '')), number(a))), [], False


def lesson_rows(root):
    path = root / 'docs/.records/LESSONS.md'
    try:
        rows = [l.strip() for l in path.read_text(encoding='utf-8').splitlines() if l.strip().startswith('|')]
    except OSError:
        return []
    split = lambda line: [c.strip().replace('\\|', '|') for c in re.split(r'(?<!\\)\|', line.strip().strip('|'))]
    if len(rows) < 2:
        return []
    header = split(rows[0])
    return [dict(zip(header, split(r))) for r in rows[2:]]


def lessons_context(root, paths=()):
    rows = lesson_rows(root)
    if not rows:
        return ''
    rules = [r for r in rows if r.get('Status', 'rule') == 'rule']
    changed = set(paths) | set(changed_files(root, timeout=5))
    matched, free_text = [], 0
    for r in rules:
        scope = r.get('Scope', '').strip().strip('`')
        if scope.lower() in ('all', '*', '**'):
            matched.append(r)
        elif re.search(r'[/*.]', scope) and ' ' not in scope:
            pattern = scope + '**' if scope.endswith('/') else scope
            if any(glob_match(pattern, k) for k in changed):
                matched.append(r)
        else:
            free_text += 1
    text = f'Lessons: {len(rows)} in docs/.records/LESSONS.md'
    if free_text:
        text += f' ({free_text} with a free-text scope: read them when the task matches)'
    for r in matched[:5]:
        text += f'\n- {r.get("ID", "?")}: {r.get("Rule", "")}'
    return text


def local_context_file(root, value):
    if not isinstance(value, str) or not value or Path(value).is_absolute():
        return None
    path = (root/value).resolve()
    return path if path.is_relative_to(root) and path.is_file() else None


def scoped_sources(root, handover):
    sources = {'docs/.records/PROJECT-MAP.md','.claude/harness/POLICY.md','docs/.records/LESSONS.md'}
    if not handover:
        return sorted(sources), [], [], []
    sources.add(handover['path'])
    reg = read_json(root/'docs/.records/registry.json',{})
    records = reg.get('artifacts',[]) if isinstance(reg,dict) else []
    index = {a['id']:a for a in records or [] if isinstance(a,dict) and isinstance(a.get('id'),str)}
    task_id = handover.get('task')
    task = index.get(task_id,{}) if isinstance(task_id,str) else {}
    def links(record):
        values = record.get('links')
        return [index[v] for v in values if isinstance(v,str) and v in index] if isinstance(values,list) else []
    linked = links(handover) + links(task)
    decisions = {a['id']:a for a in linked if a.get('kind')=='adr' and a.get('status')=='accepted'
                 and local_context_file(root,a.get('path'))}
    sources.update(a['path'] for a in decisions.values())
    candidates = [a for a in links(task) if a.get('kind')=='evidence' and a.get('result')=='pass'
                  and isinstance(a.get('links'),list) and task_id in a['links']
                  and isinstance(a.get('revision'),str) and a['revision'].startswith('sha256:')
                  and local_context_file(root,a.get('path'))]
    paths = task.get('affected_paths',[])
    return sorted(sources), list(decisions.values()), candidates, (
        [p for p in paths if isinstance(p,str)] if isinstance(paths,list) else [])


def source_fingerprints(root, sources):
    import hashlib
    fingerprints = {}
    for name in sources:
        path = local_context_file(root,name)
        try:
            fingerprints[name] = hashlib.sha256(path.read_bytes()).hexdigest() if path else None
        except OSError:
            fingerprints[name] = None
    return fingerprints


def current_evidence(root, candidates):
    if not candidates:
        return None
    import subprocess
    try:
        current = subprocess.check_output([sys.executable,'-B',str(Path(__file__).with_name('validate.py')),
                                           '--root',str(root),'--snapshot'],cwd=root,
                                          stderr=subprocess.DEVNULL,timeout=6,text=True).strip()
    except (OSError, subprocess.SubprocessError):
        return None
    valid = [a for a in candidates if a['revision']==current]
    return max(valid,key=lambda a:(str(a.get('updated','')),a['id']),default=None)


def checkpoint_path(root, event, focused):
    session_id = event.get('session_id')
    if focused and isinstance(session_id,str) and session_id:
        import hashlib
        key = hashlib.sha256(session_id.encode('utf-8')).hexdigest()
        return root/'.claude/harness/.state/checkpoints'/f'{key}.json'
    return root/CHECKPOINT


def session_start(root, event):
    parts = []
    latest, choices, scoped = select_session(root, event)
    focused = os.environ.get('HARNESS_FOCUSED_CONTEXT') == '1'
    sources, decisions, candidates, paths = scoped_sources(root, latest) if focused else ([], [], [], [])
    # Explicitly selected scoped handovers use the recorded file without loading a transcript.
    if latest:
        try:
            path = (root / latest['path']).resolve()
            body = path.read_text(encoding='utf-8') if path.is_relative_to(root) else ''
        except OSError:
            body = ''
        parts.append(f'Latest session {latest.get("id")} ({latest["path"]}). Next exact action: '
                     f'{section(body, "Next exact action") or "(not recorded)"}')
    elif choices:
        parts.append('Multiple tasks match this workspace. Ask which to resume: ' + ', '.join(choices[:10]))
    elif scoped:
        parts.append('No handover matches this workspace and branch. Ask which task to resume.')
    else:
        parts.append('Harness: no session record yet. Run /harness-status to see where the project stands.')
    runs = sorted((root / 'docs/.records/runs').glob('*/run.md'), key=lambda p: p.stat().st_mtime, reverse=True)
    if runs and not scoped:
        resume = section(runs[0].read_text(encoding='utf-8', errors='replace'), 'Resume')
        if resume and not re.match(r'^(?:workflow\s+)?complete(?:d)?(?:\b|$)', resume, re.I):
            parts.append(f'Open workflow run {runs[0].parent.name}: {resume}')
    checks = read_json(root / '.claude/harness/.state/check-state.json', {})
    if isinstance(checks, dict) and (checks.get('last_failed') or checks.get('failures')):
        attempts = checks.get('failures', 0)
        detail = f' ({attempts} attempt(s))' if attempts else ''
        parts.append(f'Project checks failed in the last run{detail}. '
                     'Run `python .claude/harness/tools/check.py` first.')
    point = {}
    if event.get('source') == 'compact' or (focused and event.get('source') == 'resume'):
        stored = read_json(checkpoint_path(root,event,focused),{})
        if isinstance(stored,dict) and stored.get('session_id') == event.get('session_id'):
            point = stored
            if focused and isinstance(point.get('sources'),dict):
                fingerprints = source_fingerprints(root,set(sources)|set(point['sources']))
                changed = [name for name, digest in sorted(fingerprints.items()) if point['sources'].get(name)!=digest]
                if changed:
                    parts.append('Sources changed since compaction: '+', '.join(changed[:6])
                                 +'. Read changed sources before acting.')
    if focused and latest and latest.get('task'):
        parts.append(f'Task: {latest["task"]}')
        constraints = section(body,'Constraints',limit=160)
        if constraints:
            parts.append('Constraints: '+constraints)
        for decision in decisions[:2]:
            path = local_context_file(root,decision['path'])
            try:
                summary = section(path.read_text(encoding='utf-8',errors='replace'),'Decision',limit=160) if path else ''
            except OSError:
                summary = ''
            parts.append(f'Decision {decision["id"]}: {summary or decision["path"]}')
        evidence = current_evidence(root,candidates)
        if evidence:
            parts.append(f'Current passing evidence: {evidence["id"]} ({evidence["path"]})')
        elif candidates:
            parts.append('Current passing evidence could not be verified. Re-run the scoped check.')
    lessons = lessons_context(root, paths)
    if lessons:
        parts.append(lessons)
    if point:
        parts.append(f'Before compaction: branch {point.get("branch")}, changed {", ".join(point.get("changed", [])[:10])}'
                     + (f', run {point["run"]}' if point.get('run') else ''))
    text = '\n'.join(parts)
    if len(text) > CONTEXT_CAP:
        text = text[:CONTEXT_CAP - 1] + '…'
    if AGY:
        emit({'injectSteps': [{'systemMessage': {'systemMessage': text}}]})
    else:
        emit({'hookSpecificOutput': {'hookEventName': 'SessionStart', 'additionalContext': text}})
    return 0


def precompact(root, event):
    import tempfile
    branch = git(root, 'rev-parse', '--abbrev-ref', 'HEAD')
    runs = sorted((root / 'docs/.records/runs').glob('*/run.md'), key=lambda p: p.stat().st_mtime, reverse=True)
    point = {'session_id': event.get('session_id'), 'time': time.strftime('%Y-%m-%dT%H:%M:%S'),
             'branch': branch.decode('utf-8', 'replace').strip() if branch else None,
             'changed': changed_files(root)[:30], 'run': runs[0].parent.name if runs else None}
    focused = os.environ.get('HARNESS_FOCUSED_CONTEXT') == '1'
    if focused:
        latest, _, _ = select_session(root,event)
        sources, _, _, _ = scoped_sources(root,latest)
        point['sources'] = source_fingerprints(root,sources)
    try:
        path = checkpoint_path(root,event,focused)
        if not path.resolve().is_relative_to(root):
            raise OSError('checkpoint would leave the workspace')
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,encoding='utf-8',delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(point,handle,ensure_ascii=False)
        try:
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    except OSError as exc:
        warn(f'checkpoint not written: {exc}')
    return 0


# ---------- which hooks really run ----------

def mark_seen(root, agent, event_name):
    """Record that this hook ran, at most once a minute. Never fails: it is only a diagnostic."""
    if os.environ.get('HARNESS_TRACE') != '1' or not (root / '.claude/harness').is_dir():
        return
    path, key = root / SEEN, f'{agent} {event_name}'
    try:
        seen = read_json(path, {})
        seen = seen if isinstance(seen, dict) else {}
        now = time.strftime('%Y-%m-%dT%H:%M')
        if seen.get(key) == now:
            return
        seen[key] = now
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f'{path.name}.{os.getpid()}.tmp')
        tmp.write_text(json.dumps(seen), encoding='utf-8')
        try:
            os.replace(tmp, path)
        except OSError:
            tmp.unlink()  # another hook is writing; the next run records it
    except OSError:
        pass


def shape(value, depth=0):
    """Field names and types only. Values can hold code or secrets, so they are never kept."""
    if isinstance(value, dict) and depth < 5:
        return {str(k)[:60]: shape(v, depth + 1) for k, v in list(value.items())[:40]}
    if isinstance(value, list) and depth < 5:
        return [shape(value[0], depth + 1)] if value else []
    return type(value).__name__


def probe(root, event):
    call = event.get('toolCall')
    names = {'event': event.get('hook_event_name') or event.get('hookEventName'),
             'tool': event.get('tool_name') or event.get('toolName')
             or (call.get('name') if isinstance(call, dict) else None)}
    names = {k: v for k, v in names.items() if isinstance(v, str) and re.fullmatch(r'[\w:.-]{1,80}', v)}
    path = root / PROBE
    if path.is_file() and path.stat().st_size > PROBE_CAP:
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as handle:
        handle.write(json.dumps({**names, 'input': shape(event)}) + '\n')
    return 0


# ---------- entry ----------

def ack_cli(paths):
    root = Path(os.environ.get('CLAUDE_PROJECT_DIR') or '.').resolve()
    if not paths:
        print('usage: hooks.py ack FILE [FILE ...]', file=sys.stderr)
        return 1
    accepted, rejected = check_ack(root, paths)
    for key in accepted:
        print(f'acknowledged: {key}')
    for path, reason in rejected:
        print(f'rejected: {path} ({reason})')
    return 1 if rejected else 0


TITLE_COMMANDS = {'setup-harness': 'Setup Harness', 'harness-start': 'Project Setup', 'harness-plan': 'Plan'}


def title_label(value):
    if not isinstance(value, str):
        return ''
    import unicodedata
    value = ''.join(ch for ch in value if not unicodedata.category(ch).startswith('C'))
    value = ' '.join(value.split()).strip(' /')
    return value[:60] if not any(ch in value for ch in ('=', ':', '@', '/', chr(92))) else ''


def session_title(root, event):
    """Read the Claude prompt event and return a title without persisting project state."""
    if (event.get('hook_event_name') != 'UserPromptSubmit' or event.get('session_title')
            or os.environ.get('HARNESS_SESSION_TITLES') == 'off'):
        return 0
    prompt = event.get('prompt')
    match = re.match(r'^\s*/([a-z-]+)(?=\s|$)(?:[ 	]+([A-Z]+-\d{3,})(?=\s|$))?',
                     prompt if isinstance(prompt, str) else '')
    if not match or match[1] not in TITLE_COMMANDS:
        return 0
    parts = [title_label(root.name) or 'Project', TITLE_COMMANDS[match[1]]]
    if match[2] and match[1] == 'harness-plan':
        registry = read_json(root / 'docs/.records/registry.json', {})
        records = registry.get('artifacts', []) if isinstance(registry, dict) else []
        if isinstance(records, list):
            for record in records:
                if isinstance(record, dict) and record.get('id') == match[2]:
                    label = title_label(record.get('title'))
                    parts.append(label or match[2])
                    break
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'UserPromptSubmit',
                                            'sessionTitle': ' \u2022 '.join(parts)}}))
    return 0


def read_only(event):
    """SessionStart can precede the first prompt. Use an explicit mode, never guess intent."""
    return event.get('permission_mode') == 'plan' or os.environ.get('HARNESS_READ_ONLY') == '1'


def main(argv):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8')
        except (AttributeError, ValueError):
            pass
    command = argv[0] if argv else ''
    if command == 'ack':
        return ack_cli(argv[1:])
    if command not in ('guard', 'session-start', 'precompact', 'probe', 'session-title'):
        print(__doc__)
        return 0 if command in ('', '-h', '--help') else 1
    if os.environ.get('HARNESS_HOOKS', '').strip().lower() == 'off':
        return 0
    try:
        event = json.loads(sys.stdin.read() or '{}')
    except ValueError:
        event = {}
    if not isinstance(event, dict):
        event = {}
    if command == 'session-title':
        cwd = event.get('cwd')
        return session_title(Path(cwd).resolve() if isinstance(cwd, str) and cwd else project_root(event), event)
    planning = read_only(event)
    if planning and command in ('probe', 'precompact'):
        return 0
    if command == 'probe':
        workspaces = event.get('workspacePaths') or event.get('workspace_roots') or ['.']
        return probe(project_root({'cwd': event.get('cwd') or workspaces[0]}), event)
    global AGY
    AGY = is_antigravity(event)
    if AGY:
        event = from_antigravity(event)
    event = from_lean_ctx(event)
    root = project_root(event)
    if planning:
        if command == 'guard':
            paths = edit_targets(event)
            # In plan mode the agent writes its own plan file outside the project; that stays allowed.
            outside = bool(paths) and all(file_key(root, path) is None for path in paths)
            if event.get('tool_name') in EDIT_TOOLS and not (outside and event.get('permission_mode') == 'plan'):
                return block('Harness: read-only planning. Return the draft in chat and stop.')
            command_text = (event.get('tool_input') or {}).get('command')
            if isinstance(command_text, str) and ack_args(command_text):
                return block('Harness: acknowledgments are disabled during read-only planning.')
    else:
        mark_seen(root, 'antigravity' if AGY else 'claude', EVENT_NAMES[command])
    return {'guard': guard, 'session-start': session_start, 'precompact': precompact}[command](root, event)


if __name__ == '__main__':
    try:
        code = main(sys.argv[1:])
    except Exception as exc:  # a hook must never block by accident
        warn(f'unexpected error, allowing the action: {type(exc).__name__}: {exc}')
        code = 0
    sys.exit(code)
