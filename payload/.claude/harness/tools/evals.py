"""Read-only summary of recorded eval runs (docs/.records/evals/*.md, from templates/eval-run.md).

Prints the pass rate per harness version and per scenario, so a change to the harness can be compared
with the runs before it. partial counts as half a pass.
"""
from pathlib import Path
from collections import Counter, defaultdict
from statistics import median
import argparse
import json
import re
import sys

FIELD = re.compile(r'^- (harness|model|tool|scenario|route|result|date|duration_ms|output_tokens|input_tokens):[ \t]*(.+?)[ \t]*$', re.M)
SCORE = {'pass': 1.0, 'partial': 0.5, 'fail': 0.0}
RESULTS = (*SCORE, 'unavailable', 'not-run')
METRICS = ('duration_ms','output_tokens','input_tokens')
CONDITIONS = ('tool','model','scenario','route')


def read_runs(root):
    runs, problems = [], []
    folder = Path(root) / 'docs/.records/evals'
    for path in sorted(folder.glob('*.md')) if folder.is_dir() else []:
        fields = dict(FIELD.findall(path.read_text(encoding='utf-8')))
        result = fields.get('result', '').lower()
        if result not in RESULTS or not fields.get('scenario') or not fields.get('harness'):
            problems.append(f'{path.name}: needs harness, scenario and a recognized result')
            continue
        for key in METRICS:
            if key in fields:
                value = fields.pop(key)
                if value.isascii() and value.isdecimal() and len(value) < 16:
                    fields[key] = int(value)
                else:
                    problems.append(f'{path.name}: invalid {key}')
        runs.append({**fields, 'result': result, 'file': path.name})
    return runs, problems


def rates(runs, key):
    groups = defaultdict(list)
    for run in runs:
        if run['result'] in SCORE:
            groups[run[key]].append(SCORE[run['result']])
    return {name: {'runs': len(s), 'rate': round(sum(s) / len(s), 3)} for name, s in sorted(groups.items())}


def summarize(runs):
    counts = Counter(run['result'] for run in runs)
    executed = [run for run in runs if run['result'] in SCORE]
    metrics = {}
    for key in METRICS:
        values = [run[key] for run in executed if key in run]
        metrics[key] = {'samples':len(values),'median':median(values) if values else None}
    return {'samples':len(runs),'executed':len(executed),
            'counts':{result:counts[result] for result in RESULTS},
            'pass_rate':round(counts['pass']/len(executed),3) if executed else None,
            'metrics':metrics}


def detailed_groups(runs, field):
    groups = defaultdict(list)
    for run in runs:
        groups[run.get(field,'unspecified')].append(run)
    return {key:summarize(group) for key,group in sorted(groups.items())}


def compare(runs, baseline, candidate):
    def grouped(version):
        groups = defaultdict(list)
        for run in runs:
            if run['harness'] == version:
                groups[tuple(run.get(key,'unspecified') for key in CONDITIONS)].append(run)
        return groups
    old,new = grouped(baseline),grouped(candidate)
    matched = []
    for key in sorted(old.keys() & new.keys()):
        a,b = summarize(old[key]),summarize(new[key])
        row = {'conditions':dict(zip(CONDITIONS,key)),'baseline':a,'candidate':b}
        for metric in METRICS:
            before,after = a['metrics'][metric]['median'],b['metrics'][metric]['median']
            row[metric.removesuffix('_ms')+'_delta'+('_ms' if metric.endswith('_ms') else '')] = (
                after-before if before is not None and after is not None else None)
        matched.append(row)
    def describe(groups, keys):
        return [{'conditions':dict(zip(CONDITIONS,key)),'results':summarize(groups[key])} for key in sorted(keys)]
    return {'baseline':baseline,'candidate':candidate,'matched':matched,
            'baseline_only':describe(old,old.keys()-new.keys()),
            'candidate_only':describe(new,new.keys()-old.keys())}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--root', default='.')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--compare', nargs=2, metavar=('BASELINE','CANDIDATE'))
    args = parser.parse_args()
    runs, problems = read_runs(args.root)
    report = {'runs': len(runs), 'by_version': rates(runs, 'harness'), 'by_scenario': rates(runs, 'scenario')}
    for label,field in (('version','harness'),('scenario','scenario'),('agent','tool'),('route','route')):
        report[f'by_{label}_detail'] = detailed_groups(runs,field)
    if args.compare:
        report['comparison'] = compare(runs,*args.compare)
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
        for group, info in report['by_version_detail'].items():
            print(f'{group}: {info["executed"]}/{info["samples"]} executed; {info["counts"]}')
        if args.compare:
            summary = report['comparison']
            print(f'Comparison: {len(summary["matched"])} matched groups, '
                  f'{len(summary["baseline_only"])} baseline-only, {len(summary["candidate_only"])} candidate-only')
            for row in summary['matched']:
                details = ', '.join(row['conditions'].values())
                print(f'  {details}: duration delta ms={row["duration_delta_ms"]}, '
                      f'output token delta={row["output_tokens_delta"]}')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
