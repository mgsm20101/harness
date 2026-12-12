"""Read-only validation of the registry, LESSONS.md and checks.json. Does not execute project commands."""
from pathlib import Path, PurePosixPath
from datetime import date
import argparse
import json
import re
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
ENFORCEMENT = re.compile(r'^(none|check|validator|policy)\b')

def check_lessons(root):
    """LESSONS.md: one table, unique L-NNN IDs, every column filled, a known enforcement."""
    path = root/'docs/harness/LESSONS.md'
    if not path.is_file(): return []
    problems, seen = [], set()
    rows = [l.strip() for l in path.read_text(encoding='utf-8').splitlines() if l.strip().startswith('|')]
    if not rows: return []
    split = lambda line: [c.strip().replace('\\|','|') for c in re.split(r'(?<!\\)\|', line.strip().strip('|'))]
    if split(rows[0]) != LESSON_COLUMNS:
        return [f'LESSONS.md: header must be {" | ".join(LESSON_COLUMNS)}']
    for line in rows[2:]:
        cells = split(line)
        if len(cells) != len(LESSON_COLUMNS) or not all(cells):
            problems.append(f'LESSONS.md: row needs all {len(LESSON_COLUMNS)} columns: {line[:60]}'); continue
        ident = cells[0]
        if not re.fullmatch(r'L-\d{3,}', ident): problems.append(f'LESSONS.md: bad ID {ident}')
        elif ident in seen: problems.append(f'LESSONS.md: duplicate {ident}')
        seen.add(ident)
        if not ENFORCEMENT.match(cells[5]): problems.append(f'{ident}: Enforced by must start with none, check, validator or policy')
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
    for i,c in enumerate(checks):
        if not isinstance(c,dict) or not c.get('name') or not c.get('command'):
            problems.append(f'checks.json: check {i} needs name and command'); continue
        if not set(c.get('on',['stop','manual'])) <= {'stop','manual'}:
            problems.append(f'checks.json: {c["name"]}: on must be stop and/or manual')
    return problems

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',default='.')
    args=parser.parse_args()
    try:
        errors,warnings=validate(args.root)
        for message in warnings: print('WARN:',message)
        for message in errors: print('ERROR:',message)
        print(f'{len(errors)} errors, {len(warnings)} warnings; document checks only')
        sys.exit(1 if errors else 0)
    except (OSError,ValueError,TypeError) as exc:
        print(f'ERROR: malformed or unreadable input: {exc}',file=sys.stderr)
        sys.exit(1)
