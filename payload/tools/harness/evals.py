"""Read-only summary of recorded eval runs (docs/harness/evals/*.md, from templates/eval-run.md).

Prints the pass rate per harness version and per scenario, so a change to the harness can be compared
with the runs before it. partial counts as half a pass.
"""
from pathlib import Path
from collections import defaultdict
import argparse
import json
import re
import sys

FIELD = re.compile(r'^- (harness|model|tool|scenario|result|date):\s*(.+?)\s*$', re.M)
SCORE = {'pass': 1.0, 'partial': 0.5, 'fail': 0.0}


def read_runs(root):
    runs, problems = [], []
    folder = Path(root) / 'docs/harness/evals'
    for path in sorted(folder.glob('*.md')) if folder.is_dir() else []:
        fields = dict(FIELD.findall(path.read_text(encoding='utf-8')))
        result = fields.get('result', '').lower()
        if result not in SCORE or not fields.get('scenario') or not fields.get('harness'):
            problems.append(f'{path.name}: needs harness, scenario and result (pass, partial or fail)')
            continue
        runs.append({**fields, 'result': result, 'file': path.name})
    return runs, problems


def rates(runs, key):
    groups = defaultdict(list)
    for run in runs:
        groups[run[key]].append(SCORE[run['result']])
    return {name: {'runs': len(s), 'rate': round(sum(s) / len(s), 3)} for name, s in sorted(groups.items())}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--root', default='.')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    runs, problems = read_runs(args.root)
    report = {'runs': len(runs), 'by_version': rates(runs, 'harness'), 'by_scenario': rates(runs, 'scenario')}
    if args.json:
        print(json.dumps({**report, 'problems': problems}, indent=2, ensure_ascii=False))
    else:
        print(f'{len(runs)} eval runs')
        for title, key in (('By harness version', 'by_version'), ('By scenario', 'by_scenario')):
            print(title + ':')
            for name, r in report[key].items():
                print(f'  {r["rate"]:>5.0%}  ({r["runs"]} runs)  {name}')
        for p in problems:
            print('WARN:', p)
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
