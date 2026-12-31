"""Read-only validation of the registry, LESSONS.md and checks.json.

--audit checks the harness setup and settings security across project, local and user settings.
It never executes project commands, writes files or prints secret values."""
from pathlib import Path, PurePosixPath
from datetime import date
import argparse
import hashlib
import os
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

REGISTRY = 'docs/.records/registry.json'
LEGACY_REGISTRY = 'docs/harness/registry.json'
STATE = '.claude/harness/.state'
# Harness 1.x kept its own files in docs/harness next to the records.
LEGACY_ENGINE = (r'(?:AGENTS-COMPAT\.md|CLAUDE\.fragment\.md|EXAMPLE\.md|GUIDE\.(?:ar|en)\.md|HARNESS-VERSION|INTEGRATION\.md|POLICY\.md'
                 r'|WORKFLOW(?:-EVALS)?\.md|checks\.json|hooks\.antigravity\.json|settings\.harness\.json|templates(?![\w-]))')


def relocate(text, commands=False, engine='.claude/harness'):
    """Rewrite 1.x paths to the 2.x layout. Records keep the commands that really ran, so commands=False leaves
    tools/harness alone. The installer moves files with this same function, so old and new paths always agree."""
    if '\\' in text:  # Windows paths, with one backslash or the two of a JSON string
        def windows(match):
            sep = match[1]
            return relocate(match[0].replace(sep, '/'), commands, engine).replace('/', sep)
        text = re.sub(r'(?<![\w.-])(?:docs|tools)(\\{1,2})harness(?:\1[\w.-]+)*', windows, text)
    for pattern, new in ((r'runs/([\w.-]+)/(spec|plan|tasks)\.md', r'docs/features/\1/\2.md'),
                         (r'STATUS\.md', 'docs/STATUS.md'), (r'bugs(?![\w-])', 'docs/bugs'),
                         (r'(?=' + LEGACY_ENGINE + ')', engine + '/'), (r'(?=[\w.<-])', 'docs/.records/')):
        text = re.sub(r'(?<![\w.-])docs/harness/' + pattern, new, text)
    text = re.sub(r'(?<![\w.-])docs/harness(?![\w-]|\.\w)', engine, text)
    return re.sub(r'(?<![\w.-])tools/harness(?![\w-]|\.\w)', engine + '/tools', text) if commands else text


def load_registry(root):
    """The registry, or an empty one before the first record. Raises when it existed and is gone."""
    path = Path(root)/REGISTRY
    if path.exists():
        return json.loads(path.read_text(encoding='utf-8'))
    if (Path(root)/LEGACY_REGISTRY).exists():
        raise ValueError('this project uses the 1.x layout; update the harness with --update to move its records')
    if committed_registry(root):
        raise ValueError(f'{REGISTRY} is committed but missing from the working tree')
    return {'schema_version': 1, 'artifacts': []}


BEHAVIOR_EVIDENCE = {'regression-test', 'unit-test', 'integration-test', 'acceptance-test', 'manual-verification'}


def snapshot(root):
    root = Path(root).resolve()
    registry = load_registry(root)
    excluded = {REGISTRY}
    excluded.update(record['path'] for record in registry['artifacts']
                    if record.get('kind') in {'evidence', 'closure'} and record.get('path'))
    try:
        listing = subprocess.check_output(['git', 'ls-files', '--cached', '--others',
                                           '--exclude-standard', '-z', '--', '.'], cwd=root,
                                          stderr=subprocess.DEVNULL)
        files = {Path(os.fsdecode(name)) for name in listing.split(b'\0') if name}
    except (OSError, subprocess.CalledProcessError):
        files = {path.relative_to(root) for path in root.rglob('*') if path.is_file()}
    digest = hashlib.sha256()
    for relative in sorted(files, key=lambda p: p.as_posix()):
        if relative.as_posix() in excluded or any(part in {'.git', '.harness', '__pycache__'} for part in relative.parts)\
                or relative.as_posix().startswith(STATE + '/'):
            continue
        path = root / relative
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError(f'cannot fingerprint linked path {relative}')
        if path.is_file():
            name = relative.as_posix().encode('utf-8')
            data = path.read_bytes()
            # Git and working trees can use different line endings for text.
            if b'\0' not in data:
                data = data.replace(b'\r\n', b'\n')
            digest.update(len(name).to_bytes(8, 'big') + name + hashlib.sha256(data).digest())
    return 'sha256:' + digest.hexdigest()


def baseline_registry(root, base):
    if not re.fullmatch(r'[0-9a-fA-F]{40}|[0-9a-fA-F]{64}', base):
        raise ValueError('baseline requires a full Git commit ID')
    prefix = subprocess.check_output(['git','rev-parse','--show-prefix'], cwd=root, text=True).strip()
    subprocess.run(['git','cat-file','-e',base+'^{commit}'], cwd=root, check=True, capture_output=True)
    for name in (REGISTRY, LEGACY_REGISTRY):
        old = subprocess.run(['git','show',f'{base}:{prefix}{name}'], cwd=root, capture_output=True)
        if old.returncode == 0:
            text = old.stdout.decode('utf-8')
            text = relocate(text) if name == LEGACY_REGISTRY else text
            return {record['id']: record for record in json.loads(text)['artifacts']}
    return {}


def committed_registry(root):
    """The registry at HEAD, so a closure that is already committed stays tied to its own revision."""
    try:
        head = subprocess.check_output(['git','rev-parse','--verify','HEAD'], cwd=root, text=True,
                                       stderr=subprocess.DEVNULL).strip()
        return baseline_registry(root, head)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError):
        return {}


def verified_evidence(record, bug=False):
    kind = record.get('evidence_type')
    scope = record.get('scope')
    if not isinstance(scope, list) or not scope or not all(isinstance(path, str) and path for path in scope):
        return False
    if kind == 'manual-verification':
        return all(isinstance(record.get(k), str) and record[k].strip()
                   for k in ('reason', 'approved_by', 'source', 'test_id'))
    return (kind in ({'regression-test'} if bug else BEHAVIOR_EVIDENCE)
            and isinstance(record.get('command'), list) and bool(record['command'])
            and all(isinstance(arg, str) and arg for arg in record['command'])
            and type(record.get('exit_code')) is int and record['exit_code'] == 0
            and all(isinstance(record.get(k), str) and record[k].strip() for k in ('test_id', 'source')))


CHANGE_KINDS = {'documentation', 'behavior', 'maintenance'}
STRICT_RISKS = {'data-loss', 'authorization', 'public-contract', 'difficult-rollback'}
WORKFLOWS = ('fast', 'standard', 'strict')


def required_workflow(record):
    factors = record.get('risk_factors', [])
    kind = record.get('change_kind')
    if not isinstance(kind, str) or kind not in CHANGE_KINDS:
        raise ValueError('change_kind must be documentation, behavior or maintenance')
    if not isinstance(factors, list) or not all(isinstance(item, str) and item in STRICT_RISKS for item in factors):
        raise ValueError('invalid risk_factors')
    if factors or record.get('severity') in ('critical', 'high'):
        return 'strict'
    return 'fast' if kind == 'documentation' else 'standard'


def text_field(value):
    return isinstance(value, str) and bool(value.strip())


def text_list(value):
    return isinstance(value, list) and bool(value) and all(text_field(item) for item in value)


def approved_exception(value):
    return isinstance(value, dict) and all(text_field(value.get(key)) for key in ('reason', 'approved_by'))


def task_verification_errors(task, index, revision):
    ident = task['id']
    errors = []
    if not any(index[link]['kind'] == 'requirement' and ident in index[link]['links'] for link in task['links']):
        errors.append(f'{ident}: engineering task needs a linked requirement')
    if not text_list(task.get('acceptance')) or not text_list(task.get('verification')):
        errors.append(f'{ident}: engineering task needs acceptance criteria and a verification command')
    if task.get('change_kind') != 'behavior' or approved_exception(task.get('tdd_exception')):
        return errors
    candidates = [index[link] for link in task['links'] if index[link]['kind'] == 'evidence'
                  and ident in index[link]['links'] and index[link].get('command') == task.get('verification')]
    reds = [item for item in candidates if item.get('test_phase') == 'red'
            and item.get('result') == 'fail' and item.get('failure_kind') == 'expected-behavior'
            and text_field(item.get('observed_failure')) and text_field(item.get('test_id'))
            and text_field(item.get('source')) and text_list(item.get('scope'))
            and item.get('evidence_type') in BEHAVIOR_EVIDENCE - {'manual-verification'}
            and type(item.get('exit_code')) is int and item['exit_code'] != 0
            and re.fullmatch(r'sha256:[0-9a-f]{64}', item['revision']) and item['revision'] != revision]
    greens = [item for item in candidates if item.get('test_phase') == 'green'
              and item.get('result') == 'pass' and item['revision'] == revision
              and item.get('evidence_type') != 'manual-verification' and verified_evidence(item)]
    if not {item['test_id'] for item in reds}.intersection(item['test_id'] for item in greens):
        errors.append(f'{ident}: missing matching red/green behavior evidence')
    return errors


def engineering_review_errors(review, level, task_ids, evidence):
    errors = []
    if not isinstance(review, dict):
        return ['engineering review is missing']
    if review.get('mode') not in ('self', 'independent', 'human') or not text_field(review.get('reviewer')):
        errors.append('engineering review needs a reviewer and actual review mode')
    if level == 'strict' and review.get('mode') == 'self' and not approved_exception(review.get('independence_exception')):
        errors.append('engineering review needs independent or human review, or approved exception')
    reviewed = review.get('task_ids', [])
    if not isinstance(reviewed, list) or not all(isinstance(item, str) for item in reviewed) or not task_ids.issubset(reviewed):
        errors.append('engineering review does not cover every task')
    if level != 'fast':
        integration_id = review.get('integration_evidence')
        integration = evidence.get(integration_id, {}) if isinstance(integration_id, str) else {}
        if integration.get('evidence_type') not in ('integration-test','acceptance-test'):
            errors.append('engineering review needs passing integrated verification')
    findings = review.get('findings')
    if not isinstance(findings, list):
        return [*errors, 'engineering review needs a findings list']
    ids = set()
    for finding in findings:
        if (not isinstance(finding, dict) or not text_field(finding.get('id'))
                or finding.get('severity') not in ('critical','high','medium','low')):
            errors.append('engineering review contains an invalid finding')
            continue
        ident, status = finding['id'], finding.get('status')
        if ident in ids:
            errors.append(f'engineering review repeats finding {ident}')
        ids.add(ident)
        if status in ('disputed', 'verified'):
            proof = finding.get('evidence')
            resolved = text_field(finding.get('reason')) and isinstance(proof, str) and proof in evidence
        elif status == 'accepted-risk':
            resolved = finding['severity'] != 'critical' and approved_exception(finding)
        else:
            resolved = status in ('open', 'fix-pending') and finding['severity'] in ('medium','low') and finding.get('blocking') is not True
        if not resolved:
            errors.append(f'engineering review finding {ident} is unresolved')
    return errors


def validate(root, strict=False, base=None):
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
    registry = root/'docs/.records/registry.json'
    if not registry.resolve().is_relative_to(root):
        return ['Registry escapes root'], []
    try:
        data = load_registry(root)
    except (OSError,ValueError) as exc:
        return [f'Cannot read registry: {exc}'], []
    if not isinstance(data,dict) or data.get('schema_version') != 1 or not isinstance(data.get('artifacts'),list):
        return ['Expected schema_version 1 and artifacts array'], []
    records = data['artifacts']; index = {}
    if not records: warnings.append('No records yet: project has not been assessed')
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
        if kind in ('feature','bug','task') and any(key in a for key in ('change_kind','risk_factors','workflow')):
            try:
                minimum = required_workflow(a)
                selected = a.get('workflow')
                if selected not in WORKFLOWS or WORKFLOWS.index(selected) < WORKFLOWS.index(minimum):
                    fail(f'{ident}: risk assessment requires {minimum} workflow')
            except ValueError as exc:
                fail(f'{ident}: {exc}')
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
    if errors: return errors,warnings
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
    historical = baseline_registry(root, base) if base else {} if strict else committed_registry(root)
    if historical and not registry.is_file(): fail(f'{REGISTRY} existed at the baseline and is missing now')
    current_snapshot = None

    def needs_strict(record):
        if historical.get(record['id']) == record and all(
            historical.get(link) == index[link] for link in record['links']
        ):
            warnings.append(f'{record["id"]}: historical closure retained at its recorded revision')
            return False
        routed = record.get('workflow') or any(
            index[link]['kind'] == 'task' and index[link].get('workflow') for link in record['links'])
        if strict or base or routed or record['revision'].startswith('sha256:'):
            return True
        warnings.append(f'{record["id"]}: legacy closure lacks strict verification')
        return False

    def check_snapshot(record):
        nonlocal current_snapshot
        if current_snapshot is None:
            current_snapshot = snapshot(root)
        if record['revision'] != current_snapshot:
            fail(f'{record["id"]}: revision does not match current content snapshot')

    for ident, bug in index.items():
        if bug['kind'] != 'bug' or bug['status'] != 'closed' or not needs_strict(bug):
            continue
        check_snapshot(bug)
        if bug.get('decision') != 'accepted':
            fail(f'{ident}: closed bug requires explicit acceptance')
        candidates = [index[link] for link in bug['links']]
        if not any(record['kind'] == 'evidence' and record['result'] == 'pass'
                   and record['revision'] == bug['revision'] and ident in record['links']
                   and verified_evidence(record, bug=True) for record in candidates):
            fail(f'{ident}: closed bug requires verified regression or approved manual evidence')
        tasks = [item for item in candidates if item['kind'] == 'task']
        routed = [item['workflow'] for item in (bug, *tasks) if 'workflow' in item]
        if routed:
            if any(task['status'] != 'done' for task in tasks):
                fail(f'{ident}: incomplete bug tasks')
            for task in tasks:
                if 'workflow' not in task:
                    fail(f'{task["id"]}: missing task workflow')
                else:
                    errors.extend(task_verification_errors(task,index,bug['revision']))
            passing = {item['id']:item for item in candidates if item['kind'] == 'evidence'
                       and item['result'] == 'pass' and item['revision'] == bug['revision']
                       and ident in item['links'] and verified_evidence(item)}
            level = max(routed, key=WORKFLOWS.index)
            errors.extend(f'{ident}: {problem}' for problem in engineering_review_errors(
                bug.get('review'), level, {task['id'] for task in tasks}, passing))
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
        enforce = needs_strict(f)
        if enforce:
            check_snapshot(f)
        if not reqs or not tasks: fail(f'{ident}: closed feature needs requirements and tasks')
        if any(a['status']!='satisfied' for a in reqs): fail(f'{ident}: unsatisfied requirements')
        if any(a['status']!='done' for a in tasks): fail(f'{ident}: incomplete tasks')
        for task in tasks:
            if 'workflow' in task and enforce:
                errors.extend(task_verification_errors(task, index, f['revision']))
            if not any(r['id'] in task['links'] and task['id'] in r['links'] for r in reqs):
                fail(f'{task["id"]}: no bidirectional feature requirement mapping')
        valid_evidence = {a['id']:a for a in evidence if a['result']=='pass' and a['revision']==f['revision'] and ident in a['links'] and (not enforce or verified_evidence(a))}
        closures = [a for a in linked if a['kind']=='closure' and a['status']=='accepted' and a['decision']=='accepted' and a['revision']==f['revision'] and ident in a['links']]
        if enforce:
            closures = [closure for closure in closures if closure.get('blocking_findings') == []]
        routed = [item['workflow'] for item in (f, *tasks) if 'workflow' in item]
        if routed and enforce:
            for task in tasks:
                if 'workflow' not in task:
                    fail(f'{task["id"]}: missing task workflow')
            level = max(routed, key=WORKFLOWS.index)
            passing = {eid: item for eid, item in valid_evidence.items() if verified_evidence(item)}
            reviewed = []
            for closure in closures:
                problems = engineering_review_errors(closure.get('review'), level, {task['id'] for task in tasks},
                                                     {eid: item for eid,item in passing.items() if eid in closure['links']})
                if not problems:
                    reviewed.append(closure)
                else:
                    errors.extend(f'{ident}: {problem}' for problem in problems)
            closures = reviewed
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
LESSON_COLUMNS_V3 = LESSON_COLUMNS_V2 + ['Last seen','Outcome']
LESSON_STATUS = {'hint','rule','superseded'}
ENFORCEMENT = re.compile(r'^(none|check|validator|policy)\b')

def lesson_result_supported(root,outcome,ident):
    registry = root/'docs/.records/registry.json'
    if not registry.resolve().is_relative_to(root.resolve()):
        return False
    try:
        document = json.loads(registry.read_text(encoding='utf-8'))
    except (OSError,ValueError):
        return False
    records = document.get('artifacts') if isinstance(document,dict) else None
    expected = {'effective':'pass','ineffective':'fail'}.get(outcome)
    return bool(expected and isinstance(records,list) and any(
        isinstance(record,dict) and record.get('id')==ident and record.get('kind')=='evidence'
        and record.get('result')==expected for record in records))


def check_lessons(root):
    """LESSONS.md: one table, unique L-NNN IDs, every column filled, a known enforcement."""
    path = root/'docs/.records/LESSONS.md'
    if not path.is_file(): return []
    problems, seen = [], set()
    rows = [l.strip() for l in path.read_text(encoding='utf-8').splitlines() if l.strip().startswith('|')]
    if not rows: return []
    split = lambda line: [c.strip().replace('\\|','|') for c in re.split(r'(?<!\\)\|', line.strip().strip('|'))]
    columns = split(rows[0])
    if columns not in (LESSON_COLUMNS, LESSON_COLUMNS_V2, LESSON_COLUMNS_V3):
        return [f'LESSONS.md: header must be {" | ".join(LESSON_COLUMNS_V3)} (older forms without the last 2 or 4 columns are accepted)']
    for line in rows[2:]:
        cells = split(line)
        if len(cells) != len(columns) or not all(cells):
            mixed = len(cells) < len(columns) and len(cells) in (len(LESSON_COLUMNS), len(LESSON_COLUMNS_V2))
            problems.append(f'LESSONS.md: row needs all {len(columns)} columns'
                            + (f' (mixed table: fill {", ".join(columns[len(cells):])} in every row)' if mixed else '') + f': {line[:60]}'); continue
        ident = cells[0]
        if not re.fullmatch(r'L-\d{3,}', ident): problems.append(f'LESSONS.md: bad ID {ident}')
        elif ident in seen: problems.append(f'LESSONS.md: duplicate {ident}')
        seen.add(ident)
        if not ENFORCEMENT.match(cells[5]): problems.append(f'{ident}: Enforced by must start with none, check, validator or policy')
        if columns in (LESSON_COLUMNS_V2, LESSON_COLUMNS_V3):
            if cells[7] not in LESSON_STATUS: problems.append(f'{ident}: Status must be hint, rule or superseded')
            if not re.fullmatch(r'[1-9]\d*', cells[8]): problems.append(f'{ident}: Seen must be a whole number of at least 1')
        if columns == LESSON_COLUMNS_V3:
            if cells[9] != '-':
                try: date.fromisoformat(cells[9])
                except ValueError: problems.append(f'{ident}: invalid Last seen date')
            if cells[10] != 'pending':
                outcome = re.fullmatch(r'(effective|ineffective) \((EVD-\d{3,})\)',cells[10])
                if not outcome or not lesson_result_supported(root,*outcome.groups()):
                    problems.append(f'{ident}: outcome must be pending or cite registered measured evidence')
    return problems

def check_checks(root):
    path = root/'.claude/harness/checks.json'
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
        directory = c.get('cwd', '.')
        if (not isinstance(directory, str) or not directory or Path(directory).is_absolute() or ':' in directory
                or not (root/directory).resolve().is_relative_to(root.resolve()) or not (root/directory).is_dir()):
            problems.append(f'checks.json: {c["name"]}: cwd must be an existing project-relative directory')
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

def covers_lean_ctx(settings):
    """True when a PreToolUse guard entry also runs for the lean-ctx edit and shell tools."""
    hooks = settings.get('hooks') if isinstance(settings.get('hooks'),dict) else {}
    matchers = [str(entry.get('matcher') or '*') for entry in hooks.get('PreToolUse') or [] if isinstance(entry,dict)
                and any('hooks.py guard' in line for _, line in hook_commands({'hooks': {'PreToolUse': [entry]}}))]
    def hit(tool):
        for matcher in matchers:
            try:
                if matcher == '*' or re.fullmatch(matcher, tool): return True
            except re.error: pass
        return False
    return hit('mcp__lean-ctx__ctx_patch') and hit('mcp__lean-ctx__ctx_shell')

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
    try: checks = json.loads((root/'.claude/harness/checks.json').read_text(encoding='utf-8'))
    except (OSError,ValueError): checks = {}
    return [c for c in (checks.get('checks') or [] if isinstance(checks,dict) else [])
            if isinstance(c,dict) and 'stop' in c.get('on',['stop','manual'])]

def seen_hooks(root, tool):
    """{event: last run time} written by hooks.py and check.py for this tool."""
    try: seen = json.loads((root/'.claude/harness/.state/hooks-seen.json').read_text(encoding='utf-8'))
    except (OSError,ValueError): seen = {}
    pairs = [(k.partition(' '), v) for k, v in seen.items()] if isinstance(seen,dict) else []
    return {event: str(v) for (agent, _, event), v in pairs if agent == tool}

def runs_checks(path):
    try: return '.claude/harness/tools/check.py' in path.read_text(encoding='utf-8', errors='replace')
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
    items = [('AGENTS.md has the harness rules', '.claude/harness' in agents, 'Merge .claude/harness/CLAUDE.fragment.md into AGENTS.md'),
             ('skills in .agents/skills', (root/'.agents/skills/harness-workflow/SKILL.md').is_file(), 'Reinstall with --tool any'),
             ('checks.json has stop checks', bool(stop_checks(root)), 'List the project checks in .claude/harness/checks.json'),
             ('git pre-commit runs check.py', pre_commit_installed(root), 'Install .claude/harness/templates/pre-commit (harness-start does it after you approve)'),
             ('CI runs check.py', ci_installed(root), 'Add .claude/harness/templates/harness-ci.yml to your CI and make it a required check'),
             ('a session record exists', has_session(root), 'Run harness-handover at the end of a session')]
    security = secrets([('CLAUDE.md', root/'CLAUDE.md'), ('AGENTS.md', root/'AGENTS.md')])
    return {'tool': 'any', 'presence': [{'check': c, 'ok': ok} for c, ok, _ in items], 'security': security, 'other_hooks': [],
            'actions': ([f'Fix {m}' for m in security] + [fix for _, ok, fix in items if not ok])[:3]}

def has_session(root):
    try: registry = json.loads((root/'docs/.records/registry.json').read_text(encoding='utf-8'))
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
                 {'check': 'AGENTS.md has the harness rules', 'ok': '.claude/harness' in agents},
                 {'check': 'a session record exists', 'ok': has_session(root)}]
    security = secrets([('CLAUDE.md', root/'CLAUDE.md'), ('AGENTS.md', root/'AGENTS.md'), *scopes.items()])
    other = sorted({f'{scope} {event}: {(line.split() or ["?"])[0]}' for scope, event, line, _ in commands
                    if '.claude/harness/tools/' not in line})
    actions = [f'Fix {m}' for m in security] + [f'Add the {p["check"]} (/harness-start merges hooks.antigravity.json)'
                                                for p in presence if not p['ok']]
    return {'tool': 'antigravity', 'presence': presence, 'security': security, 'other_hooks': other, 'actions': actions[:3]}

WORKFLOW_COMMANDS = {
    'planning': ('harness-plan','writing-plans','plan','brainstorming','plan-task','plan-project','groom-task'),
    'bugs': ('harness-bug','bug-task','systematic-debugging'),
    'verification': ('harness-evidence','verification-loop','tdd-workflow'),
    'setup': ('harness-start','setup-harness'),
    'learning': ('harness-learn','continuous-learning-v2'),
}


def skill_inventory(root, home):
    locations = [('project', root/'.claude/skills'), ('user', home/'.claude/skills')]
    plugin_file = home/'.claude/plugins/installed_plugins.json'
    try:
        plugins = json.loads(plugin_file.read_text(encoding='utf8')).get('plugins', {})
    except (OSError, ValueError, AttributeError):
        plugins = {}
    for name, installs in plugins.items() if isinstance(plugins, dict) else ():
        if not isinstance(installs, list):
            continue
        for install in installs:
            if not isinstance(install, dict) or not isinstance(install.get('installPath'), str):
                continue
            if install.get('scope') in ('project','local') and (
                not install.get('projectPath') or Path(install['projectPath']).resolve() != root
            ):
                continue
            locations.append((f'plugin {name} ({install.get("scope","unknown")})',
                              Path(install['installPath'])/'skills'))
    skills = {}
    for scope, folder in locations:
        entries = {file.parent.name for file in folder.glob('*/SKILL.md')}
        entries.update(file.stem for file in (folder.parent/'commands').glob('*.md'))
        for name in sorted(entries):
            if name.startswith('harness-') or any(name in group for group in WORKFLOW_COMMANDS.values()):
                skills.setdefault(name, []).append(scope)
    return skills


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
    try: mcp = (root/'.mcp.json').read_text(encoding='utf-8', errors='replace')
    except OSError: mcp = ''
    if 'lean-ctx' in mcp or any('lean-ctx' in line for _, _, line in commands):
        presence.append({'check': 'PreToolUse hook covers the lean-ctx tools',
                         'ok': any(covers_lean_ctx(s) for s in settings.values())})
    def has_rules(path):
        try: return '.claude/harness' in path.read_text(encoding='utf-8', errors='replace')
        except OSError: return False
    presence += [{'check': 'harness rules in .claude/rules/harness.md or CLAUDE.md',
                  'ok': has_rules(root/'.claude/rules/harness.md') or has_rules(root/'CLAUDE.md')},
                 {'check': 'checks.json has stop checks', 'ok': bool(stop_checks(root))},
                 {'check': 'deny rule for git --no-verify', 'ok': any('--no-verify' in r for r in rules('deny'))},
                 {'check': 'ask rule for .claude/harness/tools/**', 'ok': any('.claude/harness/tools/**' in r for r in rules('ask'))},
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
                    if '.claude/harness/tools/' not in line})
    actions = [f'Fix {m}' for m in security] + [f'Add the {p["check"]} (/harness-start merges settings.harness.json)'
                                                for p in presence if not p['ok']]
    skills = skill_inventory(root, home)
    overlaps = {stage: [name for name in group if name in skills]
                for stage, group in WORKFLOW_COMMANDS.items()}
    sources = {}
    for scope, event, line in commands:
        if '.claude/harness/tools/' in line:
            sources.setdefault(event, []).append(scope)
    title_scopes = [scope for scope, event, line in commands
                    if event == 'UserPromptSubmit' and 'hooks.py' in line and 'session-title' in line]
    return {'tool': 'claude', 'presence': presence, 'security': security, 'other_hooks': other,
            'actions': actions[:3], 'skills': skills,
            'skill_conflicts': {name: scopes for name, scopes in skills.items() if len(scopes) > 1},
            'workflow_overlaps': {stage: names for stage, names in overlaps.items() if len(names) > 1},
            'hook_sources': sources, 'session_title': {'configured': bool(title_scopes),
                                                      'scopes': title_scopes, 'verified': None}}

def print_audit(report):
    print(f'Harness audit ({report.get("tool", "claude")})')
    for p in report['presence']:
        note = '' if 'seen' not in p or not p['ok'] else f' - last ran {p["seen"]}' if p['seen'] else ' - no recorded run (opt in with HARNESS_TRACE=1)'
        print(('OK   ' if p['ok'] else 'MISS ') + p['check'] + note)
    for m in report['security']: print('SECURITY ' + m)
    for m in report['other_hooks']: print('INFO other hook (not the harness): ' + m)
    for name, sources in report.get('skills', {}).items():
        print(f'SKILL {name}: {", ".join(sources)}')
    for event, sources in report.get('hook_sources', {}).items():
        print(f'HOOK {event}: {", ".join(sources)}')
    for name in report.get('skill_conflicts', {}):
        print(f'CONFLICT {name}: more than one scope supplies this skill')
    for stage, names in report.get('workflow_overlaps', {}).items():
        print(f'OVERLAP {stage}: {", ".join(names)}')
    if 'session_title' in report:
        naming = report['session_title']
        print('Session title: ' + ('configured; runtime unknown' if naming['configured'] else 'not configured'))
    if report['actions']: print('Top actions:\n' + '\n'.join(f'{i}. {a}' for i, a in enumerate(report['actions'], 1)))

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',default='.')
    parser.add_argument('--strict',action='store_true',help='verify new and changed closures against the current snapshot')
    parser.add_argument('--base',help='full trusted Git baseline commit for historical closures')
    parser.add_argument('--snapshot',action='store_true',help='print current content fingerprint')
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
        if args.snapshot:
            print(snapshot(args.root))
            sys.exit(0)
        errors,warnings=validate(args.root, strict=args.strict, base=args.base)
        for message in warnings: print('WARN:',message)
        for message in errors: print('ERROR:',message)
        print(f'{len(errors)} errors, {len(warnings)} warnings; document checks only')
        sys.exit(1 if errors else 0)
    except (OSError,ValueError,TypeError,KeyError,subprocess.CalledProcessError) as exc:
        print(f'ERROR: malformed or unreadable input: {exc}',file=sys.stderr)
        sys.exit(1)
