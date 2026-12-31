"""Turns on the harness rules and hooks in a project, when the user asked for it (install.py --enable rules,hooks).

rules  Claude Code: .claude/rules/harness.md, a file of its own. Other agents: a marked block in AGENTS.md.
hooks  Claude Code: .claude/settings.json. Antigravity: .agents/hooks.json. Other agents have no harness hooks.
Everything that is already in those files stays. changes() only computes the new contents; install.py previews,
backs up and writes them, so --rollback covers them too."""
from pathlib import Path
import json
import re
import shutil
import subprocess
import sys

CHOICES = ('rules', 'hooks')
RULES_FILE = '.claude/rules/harness.md'
AGENTS_FILE = 'AGENTS.md'
SETTINGS_FILE = {'claude': '.claude/settings.json', 'antigravity': '.agents/hooks.json'}
START = '<!-- harness:start (the installer updates this block; write your own rules outside it) -->'
END = '<!-- harness:end -->'
BLOCK = re.compile(r'<!-- harness:start\b[^\n]*-->\r?\n(.*?)\r?\n?<!-- harness:end -->', re.S)


def parse(value):
    chosen = [part.strip() for part in (value or '').split(',') if part.strip()]
    unknown = [part for part in chosen if part not in CHOICES]
    if unknown:
        raise ValueError(f'Unknown --enable value: {", ".join(unknown)} (use {",".join(CHOICES)})')
    return set(chosen)


def style(data):
    """(text with \\n, its line ending, its indent, has a BOM)"""
    bom, text = data.startswith(b'\xef\xbb\xbf'), data.decode('utf-8-sig')
    indent = re.search(r'\n([ \t]+)"', text)
    return text.replace('\r\n', '\n'), '\r\n' if '\r\n' in text else '\n', indent[1] if indent else '  ', bom


def restyle(text, ending, bom):
    return (b'\xef\xbb\xbf' if bom else b'') + text.replace('\n', ending).encode('utf-8')


def agents_block(current, rules, known, digest):
    """AGENTS.md with the harness block added or brought up to date; None when there is nothing to do.
    Raises LookupError when the project changed the block itself."""
    rules = rules.decode('utf-8').replace('\r\n', '\n').strip('\n')
    block = f'{START}\n{rules}\n{END}'
    if current is None:
        return (block + '\n').encode('utf-8')
    text, ending, _, bom = style(current)
    found = BLOCK.search(text)
    if not found:
        return restyle((text.rstrip('\n') + '\n\n' if text.strip() else '') + block + '\n', ending, bom)
    if found[1].strip('\n') == rules:
        return None
    if digest(found[1].strip('\n').encode('utf-8') + b'\n') not in known:
        raise LookupError
    return restyle(text[:found.start()] + block + text[found.end():], ending, bom)


def python_command():
    """The name that starts Python 3 here. The settings file is shared, so a plain name is better than a full path."""
    for name in ('python', 'python3', 'py'):
        if shutil.which(name):
            try:
                if subprocess.run([name, '-c', 'import sys; sys.exit(sys.version_info < (3, 10))'],
                                  capture_output=True, timeout=20).returncode == 0:
                    return name
            except (OSError, subprocess.SubprocessError):
                pass
    raise ValueError('No python, python3 or py command runs Python 3.10+, and the hooks need one')


def load(name, current):
    """(settings, line ending, indent, BOM). A file that is not plain JSON is never rewritten."""
    if current is None or not current.strip():
        return {}, '\n', '  ', False
    text, ending, indent, bom = style(current)
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ValueError(f'{name} is not valid JSON ({exc}); fix it first, or merge the hooks by hand')
    if not isinstance(data, dict):
        raise ValueError(f'{name} is not a JSON object')
    return data, ending, indent, bom


def child(data, key, kind, name):
    value = data.setdefault(key, kind())
    if not isinstance(value, kind):
        raise ValueError(f'{name}: "{key}" has an unexpected type; fix it first')
    return value


def script(hook):
    """'hooks.py guard' for a harness hook in either format, else None."""
    args = hook.get('args') if isinstance(hook, dict) and isinstance(hook.get('args'), list) else []
    line = ' '.join(str(p) for p in [hook.get('command', ''), *args]) if isinstance(hook, dict) else ''
    found = re.search(r'harness[\\/]tools[\\/](\w+\.py)["\']?\s+(\S+)', line)
    return f'{found[1]} {found[2]}' if found else None


def merge_claude(current, template, notes):
    name = SETTINGS_FILE['claude']
    data, ending, indent, bom = load(name, current)
    before = json.dumps(data)
    permissions = child(data, 'permissions', dict, name)
    mine = {kind: child(permissions, kind, list, name) for kind in template['permissions']}
    for kind, rules in template['permissions'].items():
        for rule in rules:
            other = next((k for k in mine if k != kind and rule in mine[k]), None)
            if other:
                notes.append(f'{name}: your own rule stays: {other} {rule} (the harness suggests {kind})')
            elif rule not in mine[kind]:
                mine[kind].append(rule)
    hooks, python = child(data, 'hooks', dict, name), None
    for event, entries in template['hooks'].items():
        existing = child(hooks, event, list, name)
        for entry in entries:
            wanted = script(entry['hooks'][0])
            same = [e for e in existing if isinstance(e, dict) and isinstance(e.get('hooks'), list)
                    and any(script(h) == wanted for h in e['hooks'])]
            tools = {tool for e in same for tool in str(e.get('matcher', '')).split('|')}
            if same and ('' in tools or '*' in tools or set(entry.get('matcher', '').split('|')) <= tools):
                continue
            python = python or python_command()
            existing.append({**entry, 'hooks': [{**h, 'command': python} for h in entry['hooks']]})
    if json.dumps(data) == before:
        return None
    return restyle(json.dumps(data, indent=indent, ensure_ascii=False) + '\n', ending, bom)


def merge_antigravity(current, template, target, notes):
    name = SETTINGS_FILE['antigravity']
    data, ending, indent, bom = load(name, current)
    added = False
    for key, entry in template.items():
        if key in data:
            continue
        text = json.dumps(entry)
        # Antigravity can start a hook outside the project, so both paths are absolute.
        def absolute(match):
            return json.dumps(f'"{Path(sys.executable).as_posix()}" "{(target / match[1]).as_posix()}" {match[2]}')
        data[key] = json.loads(re.sub(r'"python (\S+\.py) ([^"]+)"', absolute, text))
        added = True
    if not added:
        return None
    notes.append(f'{name} has the paths of this computer; on another one, run the installer again there')
    return restyle(json.dumps(data, indent=indent, ensure_ascii=False) + '\n', ending, bom)


def changes(target, tool, chosen, rules, template, read, known, digest, refresh=False):
    """({path: new bytes}, notes). read(path) gives the current bytes or None. rules and template: the installed
    text of the rules and of this tool's hook template. refresh: also update a block that is already in AGENTS.md."""
    result, notes = {}, []
    agents = read(AGENTS_FILE)
    has_block = agents is not None and BLOCK.search(agents.decode('utf-8', 'replace')) is not None
    if 'rules' in chosen and tool != 'claude' or refresh and has_block:
        try:
            new = agents_block(agents, rules, known, digest)
            if new is not None:
                result[AGENTS_FILE] = new
        except LookupError:
            notes.append(f'{AGENTS_FILE}: the harness block was changed in this project, so it is kept. '
                         'Compare it with CLAUDE.fragment.md in the harness folder')
    if 'rules' in chosen:
        file = 'CLAUDE.md' if tool == 'claude' else AGENTS_FILE
        text = BLOCK.sub('', (read(file) or b'').decode('utf-8', 'replace'))
        if re.search(r'\.(claude|agents)/harness/|/harness-(start|workflow)\b', text):
            notes.append(f'{file} already has harness rules that were merged by hand. Remove that older copy, so the two do not disagree')
    if 'hooks' in chosen:
        if tool not in SETTINGS_FILE:
            notes.append(f'hooks: {tool} has none from the harness. Use the git and CI checks (see AGENTS-COMPAT.md)')
        else:
            name = SETTINGS_FILE[tool]
            merged = (merge_claude(read(name), template, notes) if tool == 'claude'
                      else merge_antigravity(read(name), template, target, notes))
            if merged is not None:
                result[name] = merged
    return result, notes
