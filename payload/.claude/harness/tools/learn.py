"""Preview or record a local lesson observation in LESSONS.md. Never promotes rules."""
from datetime import date
from pathlib import Path
import argparse
import os
import re
import sys
import tempfile

sys.dont_write_bytecode = True
from validate import LESSON_COLUMNS, LESSON_COLUMNS_V2, LESSON_COLUMNS_V3, check_lessons, lesson_result_supported

TEMPLATE = Path(__file__).resolve().parents[1]/'templates/lessons.md'
# The advisory forms come first: findall would otherwise read CVE-2025-6514 as CVE-2025 and count it again each time.
SOURCE = re.compile(r'CVE-\d{4}-\d{4,}|GHSA(?:-[a-z0-9]{4}){3}|[A-Z][A-Z0-9]*-\d{3,}')


def cells(line):
    return [cell.strip().replace(r'\|', '|') for cell in re.split(r'(?<!\\)\|', line.strip().strip('|'))]


def row(values):
    return '| ' + ' | '.join(value.replace('|', r'\|') for value in values) + ' |'


def record(args):
    root = Path(args.root).resolve()
    path = root/'docs/.records/LESSONS.md'
    if not path.resolve().is_relative_to(root) or path.is_symlink():
        raise ValueError('LESSONS.md must be a local project file')
    problems = check_lessons(root)
    if problems:
        raise ValueError('; '.join(problems))
    if not SOURCE.fullmatch(args.source):
        raise ValueError('Use a stable source ID, such as BUG-001, SES-001 or CVE-2025-0001')
    if any(not value.strip() or any(ord(ch) < 32 for ch in value)
           for value in (args.rule,args.scope,args.what)):
        raise ValueError('Rule, scope and observation must be nonempty single lines')
    if args.outcome != 'pending' and not re.fullmatch(r'EVD-\d{3,}',args.result_evidence or ''):
        raise ValueError('A measured outcome requires --result-evidence EVD-NNN')
    if args.outcome != 'pending' and not lesson_result_supported(root,args.outcome,args.result_evidence):
        raise ValueError('Result evidence is missing from the project registry or conflicts with the outcome')
    existed = path.is_file()  # created with the first lesson
    original = (path if existed else TEMPLATE).read_text(encoding='utf-8')
    lines = original.splitlines()
    table = [n for n,line in enumerate(lines) if line.strip().startswith('|')]
    if len(table) < 2 or table != list(range(table[0],table[-1]+1)):
        raise ValueError('Expected one contiguous lessons table')
    columns = cells(lines[table[0]])
    data = [dict(zip(columns,cells(lines[n]))) for n in table[2:]]
    for record in data:
        if columns == LESSON_COLUMNS:
            record.update(Status='rule',Seen='1')
        if columns in (LESSON_COLUMNS, LESSON_COLUMNS_V2):
            record['Last seen'],record['Outcome'] = '-', 'pending'
    matches = [record for record in data if record['Rule'].casefold() == args.rule.strip().casefold()
               and record['Scope'] == args.scope.strip() and record['Status'] != 'superseded']
    if len(matches)>1:
        raise ValueError('Several active lessons match. Reconcile them before recording recurrence.')
    stamp = args.date.isoformat()
    if matches:
        lesson = matches[0]
        sources = set(SOURCE.findall(lesson['Source']))
        if args.source not in sources:
            lesson['Source'] += ', '+args.source
            lesson['Seen'] = str(int(lesson['Seen'])+1)
            lesson['Last seen'] = max(lesson['Last seen'],stamp)
    else:
        number = max((int(r['ID'][2:]) for r in data),default=0)+1
        lesson = dict(zip(LESSON_COLUMNS_V3,[f'L-{number:03d}',stamp,args.what.strip(),args.rule.strip(),
                                           args.scope.strip(),'none',args.source,'hint','1',stamp,'pending']))
        data.append(lesson)
    if args.outcome != 'pending':
        lesson['Outcome'] = f'{args.outcome} ({args.result_evidence})'
    replacement = [row(LESSON_COLUMNS_V3),row(['---']*len(LESSON_COLUMNS_V3))]
    replacement += [row([record[key] for key in LESSON_COLUMNS_V3]) for record in data]
    if columns == LESSON_COLUMNS_V3 and lines[table[0]:table[-1]+1] == replacement:
        print(f'{lesson["ID"]}: observation already recorded')
        return
    print(f'{"APPLY" if args.apply else "PREVIEW"} {lesson["ID"]} ({lesson["Status"]}): {lesson["Seen"]} observations')
    if args.apply:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,encoding='utf-8',newline='\n',
                                         delete=False) as handle:
            temporary = Path(handle.name)
            handle.write('\n'.join(lines[:table[0]]+replacement+lines[table[-1]+1:])+'\n')
        try:
            if path.is_file() != existed or (existed and path.read_text(encoding='utf-8') != original):
                raise ValueError('LESSONS.md changed during the update; rerun the preview')
            temporary.chmod((path if existed else TEMPLATE).stat().st_mode)
            os.replace(temporary,path)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',default='.')
    for name in ('scope','rule','what','source'):
        parser.add_argument('--'+name,required=True)
    parser.add_argument('--date',type=date.fromisoformat,default=date.today())
    parser.add_argument('--outcome',choices=('pending','effective','ineffective'),default='pending')
    parser.add_argument('--result-evidence')
    parser.add_argument('--apply',action='store_true')
    try:
        record(parser.parse_args())
    except (ValueError,OSError) as error:
        print(f'ERROR: {error}',file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
