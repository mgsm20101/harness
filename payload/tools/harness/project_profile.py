"""Suggest project check commands and map declared package dependencies. Read-only."""
from pathlib import Path
import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

IGNORED = {'node_modules', 'bin', 'obj', 'build', 'dist', 'vendor', 'target',
           'venv', '__pycache__'}
HARNESS_FOLDERS = {'docs/harness', 'tools/harness'}
MARKERS = {'package.json': 'node', 'pyproject.toml': 'python', 'go.mod': 'go',
           'Cargo.toml': 'rust', 'pom.xml': 'java'}
DOC_EXTENSIONS = {'.md', '.mdx', '.rst', '.txt', '.adoc'}


def source_files(root):
    for folder, dirs, names in os.walk(root):
        directory = Path(folder)
        dirs[:] = sorted(name for name in dirs if not name.startswith('.')
                         and name not in IGNORED and not (directory/name).is_symlink()
                         and (directory/name).relative_to(root).as_posix() not in HARNESS_FOLDERS
                         and (directory/name).resolve().is_relative_to(root))
        for name in sorted(names):
            path = directory/name
            if not path.is_symlink() and path.resolve().is_relative_to(root):
                yield path


def ci_commands(root, add, notes):
    workflows = root/'.github/workflows'
    if not workflows.resolve().is_relative_to(root):
        return
    for path in sorted(workflows.glob('*.y*ml')):
        if path.is_symlink() or not path.is_file():
            continue
        lines = path.read_text(encoding='utf-8').splitlines()
        for i, line in enumerate(lines):
            step = re.fullmatch(r'(\s*)-\s+run:\s*(.+)', line)
            if not step:
                continue
            command = step[2].strip().strip('"\'')
            following = []
            for later in lines[i+1:]:
                if later.strip() and len(later)-len(later.lstrip()) <= len(step[1]):
                    break
                following.append(later)
            cwd = next((part.strip().split(':',1)[1].strip().strip('"\'')
                        for part in following if part.strip().startswith('working-directory:')), '.')
            if (command and not command.startswith(('|','>')) and '${{' not in command
                    and '${{' not in cwd and not Path(cwd).is_absolute()
                    and '..' not in Path(cwd).parts and (root/cwd).is_dir()
                    and (root/cwd).resolve().is_relative_to(root)):
                add(command, Path(cwd).as_posix(), path)
            else:
                notes.append(f'Review unsupported CI step at {path.relative_to(root)}:{i+1}')


def detect(root, changed=()):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError('Project root is not a directory')
    packages, commands, notes = {}, [], []
    sources = list(source_files(root))

    def add(command, cwd, source):
        commands.append({'command': command, 'cwd': cwd, 'source': source.relative_to(root).as_posix()})

    for path in sources:
        stack = 'dotnet' if path.suffix == '.csproj' else MARKERS.get(path.name)
        location = path.parent.relative_to(root).as_posix()
        if path.name == 'Makefile':
            for target in ('test','check','lint','build'):
                if re.search(rf'^{target}\s*:',path.read_text(encoding='utf-8'),re.M):
                    add(f'make {target}',location,path)
        if not stack:
            continue
        package = packages.setdefault(location, {'path': location,'technologies': set(),'names': set(),
                                                 'dependency_names': set(),'references': set()})
        package['technologies'].add(stack)
        try:
            if stack == 'node':
                manifest = json.loads(path.read_text(encoding='utf-8-sig'))
                if not isinstance(manifest,dict):
                    raise ValueError('package manifest must be an object')
                if isinstance(manifest.get('name'), str):
                    package['names'].add(manifest['name'])
                for key in ('dependencies','devDependencies','optionalDependencies','peerDependencies'):
                    if isinstance(manifest.get(key),dict):
                        package['dependency_names'].update(manifest[key])
                scripts = manifest.get('scripts')
                for name in ('test','check','lint','build'):
                    if isinstance(scripts,dict) and isinstance(scripts.get(name),str) and scripts[name].strip():
                        add(f'npm run {name}',location,path)
            if stack == 'dotnet':
                for item in ET.parse(path).iter():
                    include = item.attrib.get('Include')
                    if item.tag.rsplit('}',1)[-1] == 'ProjectReference' and include and '$(' not in include:
                        target = (path.parent/include.replace(chr(92),'/')).resolve()
                        if target.is_relative_to(root):
                            package['references'].add(target.parent.relative_to(root).as_posix())
        except (OSError, ValueError, ET.ParseError) as exc:
            notes.append(f'{path.relative_to(root)}: {exc}')

    dependencies = {}
    for location, package in packages.items():
        dependencies[location] = sorted(other for other, candidate in packages.items() if other != location
                                        and (other in package['references']
                                             or package['dependency_names'] & candidate['names']))
    affected = set()
    for name in changed:
        relative = Path(name.replace(chr(92),'/'))
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError(f'Expected project-relative changed path: {name}')
        owners = [path for path in packages if relative.is_relative_to(Path(path))]
        # A root package or a shared configuration can affect the whole workspace.
        owner = max(owners,key=lambda path:len(Path(path).parts)) if owners else '.'
        affected.update(packages if owner == '.' else [owner])
    if not changed:
        affected.update(packages)
    while True:
        dependents = {name for name, inputs in dependencies.items() if affected.intersection(inputs)}
        if dependents <= affected:
            break
        affected.update(dependents)

    ci_commands(root,add,notes)
    profile = ('monorepo' if len(packages)>1 else 'application' if packages else
               'documentation' if sources and all(path.suffix.lower() in DOC_EXTENSIONS for path in sources)
               else 'custom')
    if not commands:
        notes.append('No project check command discovered. Configure a project-specific check.')
    return {'profile': profile, 'affected': sorted(affected), 'commands': commands, 'notes': notes,
            'packages': [{'path': key,'technologies':sorted(value['technologies']),
                          'depends_on':dependencies[key]} for key,value in sorted(packages.items())]}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', default='.')
    parser.add_argument('--changed', action='append', default=[], help='project-relative changed path, repeatable')
    args = parser.parse_args()
    try:
        print(json.dumps(detect(args.root, args.changed), indent=2))
    except (OSError, ValueError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        sys.exit(1)
