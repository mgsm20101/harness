"""Read-only validation of the registry, LESSONS.md and checks.json.

--audit checks the harness setup and settings security across project, local and user settings.
It never executes project commands, writes files or prints secret values."""
from pathlib import Path, PurePosixPath
from datetime import date
import argparse
import json
import re
import subprocess
import sys

PLACEHOLDER = '[Fill from actual project evidence.]'

STATES = {
    'feature': {'draft','ready','active','verifying','closed','blocked','cancelled'},
    'requirement': {'draft','active','satisfied','retired'},
    'task': {'todo','active','done','blocked','cancelled'},
    'adr': {'proposed','accepted','rejected','superseded'},
    'evidence': {'recorded'}, 'closure': {'draft','accepted','rejected'},
    'session': {'recorded'}, 'document': {'draft','active','superseded','archived'},
    'release': {'draft','released','withdrawn'},
    'bug': {'open','triaged','fixing','fixed','closed','wontfix','duplicate'}
}
SEVERITIES = {'critical','high','medium','low'}
CLASSES = {'major','feature','small','chore'}
SEMVER = re.compile(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?')

def validate(root):
    root = Path(root).resolve()
    errors, warnings = [], []
    def fail(message): errors.append(message)
    def local_file(value):
        if not isinstance(value,str) or not value or '\\' in value or ':' in value:
            return False
        p = PurePosixPath(value)
        if p.is_absolute() or '..' in p.parts:
            return False
        actual = root.joinpath(*p.parts)
        return actual.resolve().is_relative_to(root) and actual.is_file()
    registry = root/'docs/harness/registry.json'
    if not registry.resolve().is_relative_to(root):
        return ['Registry escapes root'], []
    try:
        data = json.loads(registry.read_text(encoding='utf-8'))
    except (OSError,ValueError) as exc:
        return [f'Cannot read registry: {exc}'], []
    if not isinstance(data,dict) or data.get('schema_version') != 1 or not isinstance(data.get('artifacts'),list):
        return ['Expected schema_version 1 and artifacts array'], []
    records = data['artifacts']; index = {}
    if not records: warnings.append('Empty starter registry: project has not been assessed')
    for a in records:
        if not isinstance(a,dict):
            fail('Artifact must be an object'); continue
        ident = a.get('id')
        if not isinstance(ident,str) or not re.fullmatch(r'[A-Z][A-Z0-9]*-\d{3,}',ident):
            fail(f'Invalid ID: {ident!r}'); continue
        if ident in index: fail(f'Duplicate ID: {ident}')
        index[ident] = a
        if a.get('lifecycle', 'current') not in ('current', 'archived'):
            fail(f'{ident}: invalid lifecycle')
        for key in ('kind','status','owner','updated'):
            if not isinstance(a.get(key),str) or not a[key].strip(): fail(f'{ident}: missing {key}')
        kind = a.get('kind')
        if not isinstance(kind,str) or kind not in STATES:
            fail(f'{ident}: unknown kind')
        elif not isinstance(a.get('status'),str) or a['status'] not in STATES[kind]:
            fail(f'{ident}: invalid status')
        try: date.fromisoformat(a.get('updated',''))
        except (TypeError,ValueError): fail(f'{ident}: invalid ISO date')
        if not local_file(a.get('path')): fail(f'{ident}: missing or unsafe local path')
        elif PLACEHOLDER in root.joinpath(*PurePosixPath(a['path']).parts).read_text(encoding='utf-8', errors='replace'):
            fail(f'{ident}: unfilled template placeholder in {a["path"]}')
        links = a.get('links')
        if not isinstance(links,list) or not all(isinstance(x,str) for x in links):
            fail(f'{ident}: links must be string array')
        if 'class' in a and a['class'] not in CLASSES:
            fail(f'{ident}: invalid change class (use major, feature, small or chore)')
        if kind == 'release':
            if not isinstance(a.get('version'),str) or not SEMVER.fullmatch(a['version']):
                fail(f'{ident}: release needs a semantic version')
            if a.get('class') not in CLASSES:
                fail(f'{ident}: release needs a change class')
        if kind == 'bug' and a.get('severity') not in SEVERITIES:
            fail(f'{ident}: bug needs severity (critical, high, medium or low)')
        if kind in ('feature','evidence','closure','release') or (kind == 'bug' and a.get('status') in ('fixed','closed')):
            rev = a.get('revision')
            if not isinstance(rev,str) or not rev.strip() or rev.lower() in ('head','latest','unknown'):
                fail(f'{ident}: exact revision required')
        if kind == 'evidence' and a.get('result') not in ('pass','fail','not-run'):
            fail(f'{ident}: invalid evidence result')
        if kind == 'closure' and a.get('decision') not in ('accepted','rejected'):
            fail(f'{ident}: invalid closure decision')
    if errors: return errors,warnings
    for ident,a in index.items():
        for link in a['links']:
            if link not in index: fail(f'{ident}: unknown link {link}')
        if a['status'] == 'superseded':
            replacement = a.get('superseded_by')
            if not isinstance(replacement,str) or replacement not in index or replacement == ident:
                fail(f'{ident}: valid replacement required')
    for ident,b in index.items():
        if b['kind'] != 'bug': continue
        if b['status'] == 'duplicate':
            original = b.get('duplicate_of')
            if original not in index or original == ident or index[original]['kind'] != 'bug':
                fail(f'{ident}: duplicate needs duplicate_of pointing to another bug')
        if b['status'] == 'closed':
            regression = [index[x] for x in b['links'] if index[x]['kind'] == 'evidence' and index[x]['result'] == 'pass'
                          and index[x]['revision'] == b['revision'] and ident in index[x]['links']]
            if not regression: fail(f'{ident}: closed bug needs passing evidence at its revision linked both ways')
    versions = {}
    for ident,r in index.items():
        if r['kind'] != 'release': continue
        if r['version'] in versions: fail(f'{ident}: version {r["version"]} already used by {versions[r["version"]]}')
        versions[r['version']] = ident
        if r['status'] == 'released':
            for link in r['links']:
                if index[link]['kind'] == 'feature' and index[link]['status'] != 'closed':
                    fail(f'{ident}: released with unclosed feature {link}')
                if index[link]['kind'] == 'bug' and index[link]['status'] not in ('fixed','closed'):
                    fail(f'{ident}: released with unfixed bug {link}')
    if errors: return errors,warnings
    for ident,f in index.items():
        if f['kind'] != 'feature': continue
        linked = [index[x] for x in f['links']]
        reqs = [a for a in linked if a['kind']=='requirement']
        tasks = [a for a in linked if a['kind']=='task']
        evidence = [a for a in linked if a['kind']=='evidence']
        if not evidence: warnings.append(f'{ident}: no linked evidence')
        if f['status'] != 'closed': continue
        if not reqs or not tasks: fail(f'{ident}: closed feature needs requirements and tasks')
        if any(a['status']!='satisfied' for a in reqs): fail(f'{ident}: unsatisfied requirements')
        if any(a['status']!='done' for a in tasks): fail(f'{ident}: incomplete tasks')
        for task in tasks:
            if not any(r['id'] in task['links'] and task['id'] in r['links'] for r in reqs):
                fail(f'{task["id"]}: no bidirectional feature requirement mapping')
        valid_evidence = {a['id']:a for a in evidence if a['result']=='pass' and a['revision']==f['revision'] and ident in a['links']}
        closures = [a for a in linked if a['kind']=='closure' and a['status']=='accepted' and a['decision']=='accepted' and a['revision']==f['revision'] and ident in a['links']]
        if not closures: fail(f'{ident}: missing accepted closure at current revision')
        for req in reqs:
            if not any(t['id'] in req['links'] and req['id'] in t['links'] for t in tasks):
                fail(f'{req["id"]}: no bidirectional feature task mapping')
            covered = {eid for eid,e in valid_evidence.items() if eid in req['links'] and req['id'] in e['links']}
            if not covered: fail(f'{req["id"]}: missing current passing evidence')
            if not any(covered.intersection(c['links']) for c in closures):
                fail(f'{req["id"]}: closure does not reference covering evidence')
    errors.extend(check_lessons(root))
    errors.extend(check_checks(root))
    return errors,warnings

LESSON_COLUMNS = ['ID','Date','What went wrong','Rule','Scope','Enforced by','Source']
LESSON_COLUMNS_V2 = LESSON_COLUMNS + ['Status','Seen']
LESSON_STATUS = {'hint','rule','superseded'}
ENFORCEMENT = re.compile(r'^(none|check|validator|policy)\b')

def check_lessons(root):
    """LESSONS.md: one table, unique L-NNN IDs, every column filled, a known enforcement."""
    path = root/'docs/harness/LESSONS.md'
    if not path.is_file(): return []
    problems, seen = [], set()
    rows = [l.strip() for l in path.read_text(encoding='utf-8').splitlines() if l.strip().startswith('|')]
    if not rows: return []
    split = lambda line: [c.strip().replace('\\|','|') for c in re.split(r'(?<!\\)\|', line.strip().strip('|'))]
    columns = split(rows[0])
    if columns not in (LESSON_COLUMNS, LESSON_COLUMNS_V2):
        return [f'LESSONS.md: header must be {" | ".join(LESSON_COLUMNS_V2)} (or the older form without Status and Seen)']
    for line in rows[2:]:
        cells = split(line)
        if len(cells) != len(columns) or not all(cells):
            mixed = len(columns) == len(LESSON_COLUMNS_V2) and len(cells) == len(LESSON_COLUMNS)
            problems.append(f'LESSONS.md: row needs all {len(columns)} columns'
                            + (' (mixed table: fill Status and Seen in every row)' if mixed else '') + f': {line[:60]}'); continue
        ident = cells[0]
        if not re.fullmatch(r'L-\d{3,}', ident): problems.append(f'LESSONS.md: bad ID {ident}')
        elif ident in seen: problems.append(f'LESSONS.md: duplicate {ident}')
        seen.add(ident)
        if not ENFORCEMENT.match(cells[5]): problems.append(f'{ident}: Enforced by must start with none, check, validator or policy')
        if len(cells) == len(LESSON_COLUMNS_V2):
            if cells[7] not in LESSON_STATUS: problems.append(f'{ident}: Status must be hint, rule or superseded')
            if not re.fullmatch(r'[1-9]\d*', cells[8]): problems.append(f'{ident}: Seen must be a whole number of at least 1')
    return problems

def check_checks(root):
    path = root/'docs/harness/checks.json'
    if not path.is_file(): return []
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except ValueError as exc:
        return [f'checks.json: {exc}']
    checks = data.get('checks') if isinstance(data,dict) else None
    if not isinstance(checks,list): return ['checks.json: "checks" must be a list']
    problems = []
    guard = data.get('guard', {})
    exempt = guard.get('exempt', []) if isinstance(guard,dict) else None
    if not isinstance(exempt,list) or not all(isinstance(g,str) and g for g in exempt):
        problems.append('checks.json: guard.exempt must be a list of glob strings')
    for i,c in enumerate(checks):
        if not isinstance(c,dict) or not c.get('name') or not c.get('command'):
            problems.append(f'checks.json: check {i} needs name and command'); continue
        if not set(c.get('on',['stop','manual'])) <= {'stop','manual'}:
            problems.append(f'checks.json: {c["name"]}: on must be stop and/or manual')
    return problems

SECRET_PATTERNS = {
    'private key': re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----'),
    'AWS access key': re.compile(r'AKIA[0-9A-Z]{16}'),
    'GitHub token': re.compile(r'gh[pousr]_[A-Za-z0-9]{30,}'),
    'Anthropic key': re.compile(r'sk-ant-[A-Za-z0-9_-]{20,}'),
    'OpenAI-style key': re.compile(r'sk-[A-Za-z0-9]{32,}'),
    'Slack token': re.compile(r'xox[abprs]-[A-Za-z0-9-]{10,}'),
    'assigned secret': re.compile(r'(?i)(api[_-]?key|secret|token|password)["\']?\s*[:=]\s*["\'][^"\'\s]{12,}["\']'),
}
HARNESS_HOOKS = {'Stop': ['check.py'], 'PreToolUse': ['hooks.py', 'guard'],
                 'SessionStart': ['hooks.py', 'session-start'], 'PreCompact': ['hooks.py', 'precompact']}

def hook_commands(settings):
    """(event, command line) for every command hook in one settings object."""
    hooks = settings.get('hooks') if isinstance(settings,dict) else None
    for event, entries in (hooks.items() if isinstance(hooks,dict) else []):
        for entry in entries if isinstance(entries,list) else []:
            for h in ((entry.get('hooks') or []) if isinstance(entry,dict) else []):
                if isinstance(h,dict) and h.get('type') == 'command':
                    yield event, ' '.join(str(x) for x in [h.get('command','')] + list(h.get('args') or [])).replace('\\','/')

AGY_HOOKS = {'SessionStart': ['hooks.py', 'session-start'], 'PreToolUse': ['hooks.py', 'guard'], 'Stop': ['check.py']}

def antigravity_commands(hooks):
    """(event, command line, enabled) for every command in an Antigravity hooks.json (named hooks)."""
    for name, entry in (hooks.items() if isinstance(hooks,dict) else []):
        if not isinstance(entry,dict): continue
        enabled = entry.get('enabled', True) is not False
        for event, items in entry.items():
            for item in items if isinstance(items,list) else []:
                handlers = item.get('hooks') if isinstance(item,dict) and 'hooks' in item else [item]
                for h in handlers if isinstance(handlers,list) else []:
                    if isinstance(h,dict) and h.get('type','command') == 'command' and h.get('command'):
                        yield event, str(h['command']).replace('\\','/'), enabled

def stop_checks(root):
    try: checks = json.loads((root/'docs/harness/checks.json').read_text(encoding='utf-8'))
    except (OSError,ValueError): checks = {}
    return [c for c in (checks.get('checks') or [] if isinstance(checks,dict) else [])
            if isinstance(c,dict) and 'stop' in c.get('on',['stop','manual'])]

def seen_hooks(root, tool):
    """{event: last run time} written by hooks.py and check.py for this tool."""
    try: seen = json.loads((root/'.harness/hooks-seen.json').read_text(encoding='utf-8'))
    except (OSError,ValueError): seen = {}
    pairs = [(k.partition(' '), v) for k, v in seen.items()] if isinstance(seen,dict) else []
    return {event: str(v) for (agent, _, event), v in pairs if agent == tool}

def runs_checks(path):
    try: return 'tools/harness/check.py' in path.read_text(encoding='utf-8', errors='replace')
    except OSError: return False

def pre_commit_installed(root):
    try: proc = subprocess.run(['git','-C',str(root),'rev-parse','--git-path','hooks/pre-commit'],capture_output=True,timeout=5)
    except (OSError,subprocess.SubprocessError): return False
    path = proc.stdout.decode('utf-8','replace').strip()
    return ((proc.returncode == 0 and bool(path) and runs_checks(root/path)) or runs_checks(root/'.husky/pre-commit')
            or runs_checks(root/'.pre-commit-config.yaml'))

def ci_installed(root):
    files = [*(root/'.github/workflows').glob('*.y*ml'), root/'.gitlab-ci.yml', root/'azure-pipelines.yml', root/'Jenkinsfile']
    return any(runs_checks(p) for p in files)

def audit_any(root):
    """An agent without harness hooks: instructions plus the git and CI checks."""
    try: agents = (root/'AGENTS.md').read_text(encoding='utf-8', errors='replace')
    except OSError: agents = ''
    items = [('AGENTS.md has the harness rules', 'docs/harness' in agents, 'Merge docs/harness/CLAUDE.fragment.md into AGENTS.md'),
             ('skills in .agents/skills', (root/'.agents/skills/harness-workflow/SKILL.md').is_file(), 'Reinstall with --tool any'),
             ('checks.json has stop checks', bool(stop_checks(root)), 'List the project checks in docs/harness/checks.json'),
             ('git pre-commit runs check.py', pre_commit_installed(root), 'Install docs/harness/templates/pre-commit (harness-start does it after you approve)'),
             ('CI runs check.py', ci_installed(root), 'Add docs/harness/templates/harness-ci.yml to your CI and make it a required check'),
             ('a session record exists', has_session(root), 'Run harness-handover at the end of a session')]
    security = secrets([('CLAUDE.md', root/'CLAUDE.md'), ('AGENTS.md', root/'AGENTS.md')])
    return {'tool': 'any', 'presence': [{'check': c, 'ok': ok} for c, ok, _ in items], 'security': security, 'other_hooks': [],
            'actions': ([f'Fix {m}' for m in security] + [fix for _, ok, fix in items if not ok])[:3]}

def has_session(root):
    try: registry = json.loads((root/'docs/harness/registry.json').read_text(encoding='utf-8'))
    except (OSError,ValueError): registry = {}
    records = registry.get('artifacts') if isinstance(registry,dict) else None
    return any(isinstance(a,dict) and a.get('kind') == 'session' for a in records or [])

def secrets(files):
    found = []
    for name, path in files:
        try: lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
        except OSError: continue
        for number, line in enumerate(lines, 1):
            label = next((label for label, rx in SECRET_PATTERNS.items() if rx.search(line)), None)
            if label: found.append(f'{name}:{number}: looks like a secret ({label}); move it out of this file')
    return found

def audit_antigravity(root, home):
    scopes = {'.agents/hooks.json': root/'.agents/hooks.json', '~/.gemini/config/hooks.json': home/'.gemini/config/hooks.json'}
    commands = []
    for name, path in scopes.items():
        try: data = json.loads(path.read_text(encoding='utf-8'))
        except FileNotFoundError: continue
        except (OSError,ValueError): print(f'WARN: cannot read {name}', file=sys.stderr); continue
        commands += [(name, event, line, on) for event, line, on in antigravity_commands(data)]
    seen = seen_hooks(root, 'antigravity')
    presence = [{'check': f'{event} hook ({" ".join(words)}), enabled',
                 'ok': any(e == event and on and all(w in line for w in words) for _, e, line, on in commands),
                 'seen': seen.get(event)}
                for event, words in AGY_HOOKS.items()]
    try: agents = (root/'AGENTS.md').read_text(encoding='utf-8', errors='replace')
    except OSError: agents = ''
    presence += [{'check': 'checks.json has stop checks', 'ok': bool(stop_checks(root))},
                 {'check': 'skills in .agents/skills', 'ok': (root/'.agents/skills/harness-workflow/SKILL.md').is_file()},
                 {'check': 'AGENTS.md has the harness rules', 'ok': 'docs/harness' in agents},
                 {'check': 'a session record exists', 'ok': has_session(root)}]
    security = secrets([('CLAUDE.md', root/'CLAUDE.md'), ('AGENTS.md', root/'AGENTS.md'), *scopes.items()])
    other = sorted({f'{scope} {event}: {(line.split() or ["?"])[0]}' for scope, event, line, _ in commands
                    if 'tools/harness/' not in line})
    actions = [f'Fix {m}' for m in security] + [f'Add the {p["check"]} (/harness-start merges hooks.antigravity.json)'
                                                for p in presence if not p['ok']]
    return {'tool': 'antigravity', 'presence': presence, 'security': security, 'other_hooks': other, 'actions': actions[:3]}

def audit(root, home=None, tool=None):
    """Read-only: harness presence, config security, other hooks and the top 3 actions. Never prints secret values.
    tool: 'claude', 'antigravity' or 'any'; None detects it from the installed files (claude first)."""
    root = Path(root).resolve(); home = Path(home) if home else Path.home()
    if tool is None:
        if (root/'.claude/settings.json').is_file() or (root/'.claude/skills/harness-workflow').is_dir(): tool = 'claude'
        elif (root/'.agents/hooks.json').is_file() or (root/'.agents/agents').is_dir(): tool = 'antigravity'
        else: tool = 'any' if (root/'.agents/skills/harness-workflow').is_dir() else 'claude'
    if tool == 'any':
        return audit_any(root)
    if tool == 'antigravity':
        return audit_antigravity(root, home)
    scopes = {'.claude/settings.json': root/'.claude/settings.json',
              '.claude/settings.local.json': root/'.claude/settings.local.json',
              '~/.claude/settings.json': home/'.claude/settings.json'}
    settings = {}
    for name, path in scopes.items():
        try: data = json.loads(path.read_text(encoding='utf-8'))
        except FileNotFoundError: continue
        except (OSError,ValueError): print(f'WARN: cannot read {name}', file=sys.stderr); continue
        if isinstance(data,dict): settings[name] = data
    perms = lambda s: s.get('permissions') if isinstance(s.get('permissions'),dict) else {}
    rules = lambda kind: [r for s in settings.values() for r in (perms(s).get(kind) or []) if isinstance(r,str)]
    commands = [(scope, event, line) for scope, s in settings.items() for event, line in hook_commands(s)]
    seen = seen_hooks(root, 'claude')
    presence = [{'check': f'{event} hook ({" ".join(words)})',
                 'ok': any(e == event and all(w in line for w in words) for _, e, line in commands),
                 'seen': seen.get(event)}
                for event, words in HARNESS_HOOKS.items()]
    presence += [{'check': 'checks.json has stop checks', 'ok': bool(stop_checks(root))},
                 {'check': 'deny rule for git --no-verify', 'ok': any('--no-verify' in r for r in rules('deny'))},
                 {'check': 'ask rule for tools/harness/**', 'ok': any('tools/harness/**' in r for r in rules('ask'))},
                 {'check': 'a session record exists', 'ok': has_session(root)}]
    security = []
    for scope, s in settings.items():
        mode = perms(s).get('defaultMode')
        if mode in ('bypassPermissions','dontAsk'):
            security.append(f'{scope}: defaultMode is {mode}, so ask rules and prompts are skipped')
        for rule in perms(s).get('allow') or []:
            if rule in ('Bash','Bash(*)'): security.append(f'{scope}: allow has {rule}, so every shell command runs unasked')
        env = s.get('env') if isinstance(s.get('env'),dict) else {}
        if scope == '.claude/settings.json' and str(env.get('HARNESS_HOOKS','')).lower() == 'off':
            security.append(f'{scope}: HARNESS_HOOKS=off is committed for the whole team; use settings.local.json')
    security += secrets([('CLAUDE.md', root/'CLAUDE.md'), ('AGENTS.md', root/'AGENTS.md'), *scopes.items()])
    other = sorted({f'{scope} {event}: {(line.split() or ["?"])[0]}' for scope, event, line in commands
                    if 'tools/harness/' not in line})
    actions = [f'Fix {m}' for m in security] + [f'Add the {p["check"]} (/harness-start merges settings.harness.json)'
                                                for p in presence if not p['ok']]
    return {'tool': 'claude', 'presence': presence, 'security': security, 'other_hooks': other, 'actions': actions[:3]}

def print_audit(report):
    print(f'Harness audit ({report.get("tool", "claude")})')
    for p in report['presence']:
        note = '' if 'seen' not in p or not p['ok'] else f' - last ran {p["seen"]}' if p['seen'] else ' - configured, but never ran'
        print(('OK   ' if p['ok'] else 'MISS ') + p['check'] + note)
    for m in report['security']: print('SECURITY ' + m)
    for m in report['other_hooks']: print('INFO other hook (not the harness): ' + m)
    if report['actions']: print('Top actions:\n' + '\n'.join(f'{i}. {a}' for i, a in enumerate(report['actions'], 1)))

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',default='.')
    parser.add_argument('--audit',action='store_true',help='harness setup audit; exit 1 only for a config-security finding')
    parser.add_argument('--home',help='folder whose .claude/settings.json (or .gemini/config/hooks.json) is the user scope (default: your home folder)')
    parser.add_argument('--tool',choices=('claude','antigravity','any'),help='with --audit: which tool to audit (default: detected)')
    parser.add_argument('--json',action='store_true',help='with --audit: print the report as JSON')
    args=parser.parse_args()
    for stream in (sys.stdout, sys.stderr):
        try: stream.reconfigure(encoding='utf-8')
        except (AttributeError, ValueError): pass
    if args.audit:
        try: report = audit(args.root, args.home, args.tool)
        except (OSError,ValueError,TypeError) as exc:
            print(f'ERROR: audit failed: {exc}',file=sys.stderr); sys.exit(1)
        if args.json: print(json.dumps(report, indent=2, ensure_ascii=False))
        else: print_audit(report)
        sys.exit(1 if report['security'] else 0)
    try:
        errors,warnings=validate(args.root)
        for message in warnings: print('WARN:',message)
        for message in errors: print('ERROR:',message)
        print(f'{len(errors)} errors, {len(warnings)} warnings; document checks only')
        sys.exit(1 if errors else 0)
    except (OSError,ValueError,TypeError) as exc:
        print(f'ERROR: malformed or unreadable input: {exc}',file=sys.stderr)
        sys.exit(1)
