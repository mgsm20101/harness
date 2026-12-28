"""Run the project's own checks (tests, lint, build) listed in .claude/harness/checks.json.

Commands run without a shell, each with a timeout. Exit codes: 0 all passed, 2 a check failed, 1 config error.

--hook is for a Stop hook (Claude Code: .claude/harness/settings.harness.json; Antigravity: hooks.antigravity.json):
  - exit 2 (Antigravity: {"decision": "continue"}) sends the failure back, so the agent fixes it before stopping;
  - after MAX_ATTEMPTS failures in one turn it lets Claude stop and tells the user;
  - it skips the run when nothing changed since the last pass;
  - with no checks.json or no "stop" checks it does nothing;
  - HARNESS_HOOKS=off turns it off (the pre-commit hook and CI do not use --hook, so they still check).
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

CONFIG = Path('.claude/harness/checks.json')
STATE = Path('.claude/harness/.state/check-state.json')
MAX_ATTEMPTS = 3
TAIL = 30
# Antigravity stops that are not "the agent thinks it is done": never run the checks for these.
NOT_DONE = {'USER_CANCELED', 'ERROR', 'MAX_INVOCATIONS', 'MAX_FORCED_INVOCATIONS', 'MAX_TOKEN_BUDGET_EXCEEDED'}


def load_checks(root, on):
    path = root / CONFIG
    if not path.is_file():
        raise FileNotFoundError(f'{CONFIG} not found: list the project checks there first (see /harness-understand)')
    data = json.loads(path.read_text(encoding='utf-8'))
    checks = data.get('checks') if isinstance(data, dict) else None
    if not isinstance(checks, list):
        raise ValueError(f'{CONFIG}: "checks" must be a list')
    selected = []
    for i, c in enumerate(checks):
        if not isinstance(c, dict) or not c.get('name') or not c.get('command'):
            raise ValueError(f'{CONFIG}: check {i} needs "name" and "command"')
        when = c.get('on', ['stop', 'manual'])
        if on in when:
            selected.append(c)
    return selected


def argv(command):
    """A list is used as is; a string is split like a POSIX shell, but never run through one."""
    parts = list(command) if isinstance(command, list) else shlex.split(command)
    if not parts or not all(isinstance(p, str) for p in parts):
        raise ValueError(f'bad command: {command!r}')
    exe = shutil.which(parts[0])
    if exe is None:
        raise FileNotFoundError(f'command not found: {parts[0]}')
    return [exe, *parts[1:]]


def run_check(root, check):
    timeout = check.get('timeout', 600)
    try:
        directory = check.get('cwd', '.')
        if not isinstance(directory, str) or not directory or Path(directory).is_absolute() or ':' in directory:
            raise ValueError('check cwd must be project-relative')
        cwd = (root / directory).resolve()
        if not cwd.is_relative_to(root.resolve()) or not cwd.is_dir():
            raise ValueError('check cwd is missing or outside the project')
        proc = subprocess.run(argv(check['command']), cwd=cwd, capture_output=True, text=True,
                              encoding='utf-8', errors='replace', timeout=timeout)
    except subprocess.TimeoutExpired:
        return {'name': check['name'], 'passed': False, 'status': 'BLOCKED', 'exit': None, 'tail': f'timed out after {timeout}s'}
    except (OSError, ValueError) as exc:
        return {'name': check['name'], 'passed': False, 'status': 'BLOCKED', 'exit': None, 'tail': str(exc)}
    raw = proc.stdout + '\n' + proc.stderr
    pattern = check.get('test_count_pattern')
    if proc.returncode == 0 and pattern is not None:
        try:
            counts = [int(m[1]) for m in re.finditer(pattern, raw)]
        except (TypeError, ValueError, IndexError, re.error):
            counts = []
        if not counts or counts[-1] <= 0:
            return {'name': check['name'], 'passed': False, 'exit': 0,
                    'status': 'BLOCKED' if not counts else 'FAILED',
                    'tail': 'A positive test count was not verified'}
    output = raw.strip().splitlines()
    return {'name': check['name'], 'passed': proc.returncode == 0, 'status': 'PASSED' if proc.returncode == 0 else 'FAILED',
            'exit': proc.returncode,
            'tail': '\n'.join(output[-TAIL:])}


def summary(results):
    labels = {'FAILED': 'FAIL', 'PASSED': 'PASS', 'BLOCKED': 'BLOCKED'}
    lines = []
    for r in results:
        label = 'PASS' if r['passed'] else labels.get(r.get('status'), 'FAIL')
        lines.append(f'{label} {r["name"]}' + ('' if r['exit'] is None else f' (exit {r["exit"]})'))
        if not r['passed'] and r['tail']:
            lines += ['  ' + line for line in r['tail'].splitlines()]
    return '\n'.join(lines)


def fingerprint(root):
    """Hash of the commit, the changes to tracked files and the content of untracked files.
    None outside git and before the first commit: the checks then always run."""
    def git(*args):
        return subprocess.run(['git', *args], cwd=root, capture_output=True, check=True).stdout
    try:
        total = hashlib.sha256(b'\0'.join([git('rev-parse', 'HEAD'), git('status', '--porcelain'), git('diff', 'HEAD')]))
        # git status and git diff do not show the content of untracked files.
        for name in git('ls-files', '--others', '--exclude-standard', '-z', '--', ':/').split(b'\0'):
            path = Path(root, os.fsdecode(name))
            total.update(b'\0' + name + b'\0')
            if name and path.is_file():
                with path.open('rb') as handle:
                    while chunk := handle.read(1 << 20):
                        total.update(chunk)
    except (OSError, subprocess.CalledProcessError):
        return None
    return total.hexdigest()


def read_state(root):
    try:
        return json.loads((root / STATE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def write_state(root, state):
    path = root / STATE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state), encoding='utf-8')


def hook(root, root_given=True):
    if os.environ.get('HARNESS_HOOKS', '').strip().lower() == 'off':
        return 0
    try:
        event = json.loads(sys.stdin.read() or '{}')
    except (OSError, ValueError):
        event = {}
    if not isinstance(event, dict):
        event = {}
    agy = any(k in event for k in ('conversationId', 'hookEventName', 'terminationReason'))
    execution = 0
    if agy:
        if event.get('terminationReason') in NOT_DONE or event.get('fullyIdle') is False:
            return 0
        number = event.get('executionNum')
        if type(number) is int and number > 0:
            execution = number
        event['stop_hook_active'] = bool(event.get('continuationActive')) or execution > 0
        workspaces = event.get('workspacePaths') or []
        if not root_given and (event.get('cwd') or workspaces):
            root = Path(event.get('cwd') or workspaces[0]).resolve()
    try:
        sys.dont_write_bytecode = True  # leave no __pycache__ in the project
        from hooks import mark_seen, read_only  # same folder
        if read_only(event):
            return 0
        mark_seen(root, 'antigravity' if agy else 'claude', 'Stop')
    except ImportError:
        pass  # hooks.py kept from an older version
    try:
        checks = load_checks(root, 'stop')
    except FileNotFoundError:
        return 0
    if not checks:
        return 0
    state = read_state(root)
    if not event.get('stop_hook_active'):
        state['failures'] = 0  # a new turn: the attempt count starts again
    current = fingerprint(root)
    if current is not None and current == state.get('passed') and not state.get('last_failed'):
        return 0
    results = [run_check(root, c) for c in checks]
    if all(r['passed'] for r in results):
        write_state(root, {'passed': current, 'failures': 0})
        return 0
    failures = max(state.get('failures', 0), execution) + 1
    if failures >= MAX_ATTEMPTS:
        write_state(root, {'passed': state.get('passed'), 'failures': 0, 'last_failed': True})
        message = (f'Harness checks still fail after {MAX_ATTEMPTS} attempts. '
                   'Stop and report to the user what was tried; suggest /harness-learn.\n' + summary(results))
        print(json.dumps({'decision': 'stop', 'reason': message} if agy else {'systemMessage': message}))
        return 0
    write_state(root, {'passed': state.get('passed'), 'failures': failures, 'last_failed': True})
    message = f'Harness checks failed (attempt {failures} of {MAX_ATTEMPTS}). Fix the cause, then finish.\n' + summary(results)
    if agy:
        print(json.dumps({'decision': 'continue', 'reason': message}))
        return 0
    print(message, file=sys.stderr)
    return 2


def check_index(root, args):
    def git(*command):
        return subprocess.run(['git', *command], cwd=root, check=True, capture_output=True).stdout

    try:
        top = Path(os.fsdecode(git('rev-parse', '--show-toplevel').rstrip(b'\r\n'))).resolve()
        entries = git('ls-files', '--stage', '-z', ':/').split(b'\0')
        if any(entry.startswith((b'160000 ', b'120000 ')) for entry in entries):
            raise ValueError('staged submodules or symlinks need a separately verified checkout')
        keys = git('rev-parse', '--local-env-vars').decode().splitlines()
        with tempfile.TemporaryDirectory(prefix='harness-index-') as staging:
            git('-C', str(top), 'checkout-index', '--all', '--force', '--ignore-skip-worktree-bits',
                '--prefix='+Path(staging).as_posix()+'/')
            staged_root = Path(staging) / root.relative_to(top)
            # Use the running harness, but source the check configuration and cwd from the index.
            clean_env = {k:v for k,v in os.environ.items() if k not in keys}
            flags = (['--strict'] if args.strict else []) + (['--json'] if args.json else [])
            return subprocess.run([sys.executable, str(Path(__file__).resolve()),
                                   '--root', str(staged_root), '--on', args.on, *flags],
                                  cwd=staged_root, env=clean_env).returncode
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f'BLOCKED: cannot check Git index: {exc}', file=sys.stderr)
        return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--root', default=os.environ.get('CLAUDE_PROJECT_DIR'))
    parser.add_argument('--on', default='manual', choices=('manual', 'stop'))
    parser.add_argument('--index', action='store_true', help='check an isolated staged snapshot')
    parser.add_argument('--strict', action='store_true', help='require configured checks')
    parser.add_argument('--json', action='store_true', help='print results as JSON')
    parser.add_argument('--hook', action='store_true', help='Stop hook mode (Claude Code or Antigravity)')
    args = parser.parse_args()
    root = Path(args.root or '.').resolve()
    if args.index:
        return check_index(root, args)
    if args.hook:
        try:
            return hook(root, root_given=bool(args.root))
        except (OSError, ValueError) as exc:
            print(f'Harness check hook error: {exc}', file=sys.stderr)
            return 1
    try:
        checks = load_checks(root, args.on)
    except (OSError, ValueError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1
    if args.strict and not checks:
        config = json.loads((root / CONFIG).read_text(encoding='utf-8'))
        exception = config.get('strict_exception')
        approved = isinstance(exception, dict) and all(
            isinstance(exception.get(key), str) and exception[key].strip()
            for key in ('scope', 'reason', 'approved_by')
        )
        if approved:
            report = {key: exception[key] for key in ('scope', 'reason', 'approved_by')}
            print(json.dumps({'status': 'SKIPPED', **report}) if args.json else
                  f'SKIPPED by {report["approved_by"]} ({report["scope"]}): {report["reason"]}')
            return 0
        print(json.dumps({'status': 'NOT_CONFIGURED'}) if args.json else 'NOT_CONFIGURED: no selected checks')
        return 1
    results = [run_check(root, c) for c in checks]
    print(json.dumps(results, indent=2) if args.json else (summary(results) or f'No checks for "{args.on}".'))
    return 0 if all(r['passed'] for r in results) else 2


if __name__ == '__main__':
    sys.exit(main())
