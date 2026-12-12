"""Run the project's own checks (tests, lint, build) listed in docs/harness/checks.json.

Commands run without a shell, each with a timeout. Exit codes: 0 all passed, 2 a check failed, 1 config error.

--hook is for a Claude Code Stop hook (see docs/harness/settings.harness.json):
  - exit 2 sends the failure back to Claude, so it fixes it before stopping;
  - after MAX_ATTEMPTS failures in one turn it lets Claude stop and tells the user;
  - it skips the run when nothing changed since the last pass;
  - with no checks.json or no "stop" checks it does nothing.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys

CONFIG = Path('docs/harness/checks.json')
STATE = Path('.harness/check-state.json')
MAX_ATTEMPTS = 3
TAIL = 30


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
        proc = subprocess.run(argv(check['command']), cwd=root, capture_output=True, text=True,
                              encoding='utf-8', errors='replace', timeout=timeout)
    except subprocess.TimeoutExpired:
        return {'name': check['name'], 'passed': False, 'exit': None, 'tail': f'timed out after {timeout}s'}
    except (OSError, ValueError) as exc:
        return {'name': check['name'], 'passed': False, 'exit': None, 'tail': str(exc)}
    output = (proc.stdout + proc.stderr).strip().splitlines()
    return {'name': check['name'], 'passed': proc.returncode == 0, 'exit': proc.returncode,
            'tail': '\n'.join(output[-TAIL:])}


def summary(results):
    lines = []
    for r in results:
        lines.append(f'{"PASS" if r["passed"] else "FAIL"} {r["name"]}' + ('' if r['exit'] is None else f' (exit {r["exit"]})'))
        if not r['passed'] and r['tail']:
            lines += ['  ' + line for line in r['tail'].splitlines()]
    return '\n'.join(lines)


def fingerprint(root):
    """Hash of the working-tree changes, or None outside git."""
    try:
        status = subprocess.run(['git', 'status', '--porcelain'], cwd=root, capture_output=True, check=True).stdout
        diff = subprocess.run(['git', 'diff', 'HEAD'], cwd=root, capture_output=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return hashlib.sha256(status + b'\0' + diff).hexdigest()


def read_state(root):
    try:
        return json.loads((root / STATE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def write_state(root, state):
    path = root / STATE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state), encoding='utf-8')


def hook(root):
    try:
        event = json.loads(sys.stdin.read() or '{}')
    except (OSError, ValueError):
        event = {}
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
    if current is not None and current == state.get('passed'):
        return 0
    results = [run_check(root, c) for c in checks]
    if all(r['passed'] for r in results):
        write_state(root, {'passed': current, 'failures': 0})
        return 0
    failures = state.get('failures', 0) + 1
    if failures >= MAX_ATTEMPTS:
        write_state(root, {'passed': state.get('passed'), 'failures': 0})
        print(json.dumps({'systemMessage': f'Harness checks still fail after {MAX_ATTEMPTS} attempts. '
                          'Stop and report to the user what was tried; suggest /harness-learn.\n' + summary(results)}))
        return 0
    write_state(root, {'passed': state.get('passed'), 'failures': failures})
    print(f'Harness checks failed (attempt {failures} of {MAX_ATTEMPTS}). Fix the cause, then finish.\n' + summary(results),
          file=sys.stderr)
    return 2


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--root', default=os.environ.get('CLAUDE_PROJECT_DIR', '.'))
    parser.add_argument('--on', default='manual', choices=('manual', 'stop'))
    parser.add_argument('--json', action='store_true', help='print results as JSON')
    parser.add_argument('--hook', action='store_true', help='Claude Code Stop hook mode')
    args = parser.parse_args()
    root = Path(args.root).resolve()
    if args.hook:
        try:
            return hook(root)
        except (OSError, ValueError) as exc:
            print(f'Harness check hook error: {exc}', file=sys.stderr)
            return 1
    try:
        checks = load_checks(root, args.on)
    except (OSError, ValueError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1
    results = [run_check(root, c) for c in checks]
    print(json.dumps(results, indent=2) if args.json else (summary(results) or f'No checks for "{args.on}".'))
    return 0 if all(r['passed'] for r in results) else 2


if __name__ == '__main__':
    sys.exit(main())
