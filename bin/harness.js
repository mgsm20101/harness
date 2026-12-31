#!/usr/bin/env node
// npx front end for tools/install.py. Asks where to install, previews, then installs on confirmation.
// Usage: npx github:mgsm20101/harness [--tool claude|codex|antigravity|any] [--scope project|user] [--target DIR] [--enable rules,hooks] [--yes] [--dry-run]
'use strict';
const { spawnSync } = require('child_process');
const path = require('path');
const os = require('os');
const fs = require('fs');
const readline = require('readline');

const ROOT = path.resolve(__dirname, '..');
const INSTALLER = path.join(ROOT, 'tools', 'install.py');
const TOOLS = ['claude', 'codex', 'antigravity', 'any'];
const SCOPES = ['project', 'user'];
const HOMES = { claude: '.claude', codex: '.agents', antigravity: path.join('.gemini', 'config'), any: '.agents' };
const APP = { claude: 'Claude Code', codex: 'Codex', antigravity: 'Antigravity', any: 'your agent' };
// The harness lives in one folder per project; a second agent reuses the one that is already there.
const ENGINES = ['.claude/harness', '.agents/harness'];
const engineOf = target => ENGINES.find(e => fs.existsSync(path.join(target, e, 'HARNESS-VERSION')));
const RULES = { claude: '.claude/rules/harness.md', codex: 'a block in AGENTS.md', antigravity: 'a block in AGENTS.md', any: 'a block in AGENTS.md' };
const HOOKS = { claude: '.claude/settings.json', antigravity: '.agents/hooks.json' };

function fail(message, code = 1) {
  console.error(`harness: ${message}`);
  process.exit(code);
}

function parseArgs(argv) {
  const opts = { tool: null, scope: null, target: null, yes: false, dryRun: false, update: false, enable: null };
  const takeValue = (i, name) => {
    if (i + 1 >= argv.length || argv[i + 1].startsWith('--')) fail(`${name} needs a value`, 2);
    return argv[i + 1];
  };
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === 'install') continue;
    else if (arg === '--tool') opts.tool = takeValue(i++, arg);
    else if (arg === '--scope') opts.scope = takeValue(i++, arg);
    else if (arg === '--target') opts.target = takeValue(i++, arg);
    else if (arg === '--enable') opts.enable = takeValue(i++, arg);
    else if (arg === '--yes' || arg === '-y') opts.yes = true;
    else if (arg === '--dry-run') opts.dryRun = true;
    else if (arg === '--update' || arg === 'update') opts.update = true;
    else if (arg === '--help' || arg === '-h') {
      console.log('Usage: harness [--tool claude|codex|antigravity|any] [--scope project|user] [--target DIR] [--update] [--enable rules,hooks] [--yes] [--dry-run]\n' +
        '  project: the full harness into the target folder (default: current folder)\n' +
        '  user:    portable skills into ~/.claude/skills (claude), ~/.agents/skills (codex, any)\n' +
        '           or ~/.gemini/config/skills (antigravity)\n' +
        '  any:     every other agent that reads AGENTS.md and .agents/skills (Cursor, Copilot, OpenCode, ...)\n' +
        '  update:  chosen automatically when the harness is already there; untouched files are replaced\n' +
        '           (backed up), files you changed are kept and the new version is staged for you to merge; a 1.x project is moved to the 2.x layout\n' +
        '  enable:  rules = the agent picks the skill from your words; hooks = it is stopped before destructive commands.\n' +
        '           Your own content in those files stays, and the change can be rolled back\n' +
        'Without options it asks. --dry-run only previews. --yes installs without asking.');
      process.exit(0);
    } else fail(`unknown argument: ${arg}`, 2);
  }
  if (opts.tool && !TOOLS.includes(opts.tool)) fail('--tool must be claude, codex, antigravity or any (for any other agent)', 2);
  if (opts.scope && !SCOPES.includes(opts.scope)) fail('--scope must be project or user', 2);
  return opts;
}

function findPython() {
  const candidates = process.platform === 'win32'
    ? [['py', ['-3']], ['python', []], ['python3', []]]
    : [['python3', []], ['python', []]];
  for (const [cmd, pre] of candidates) {
    const probe = spawnSync(cmd, [...pre, '-c', 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'], { stdio: 'ignore' });
    if (probe.status === 0) return [cmd, pre];
  }
  fail('Python 3.10+ not found (tried ' + candidates.map(c => [c[0], ...c[1]].join(' ')).join(', ') + ').');
}

function ask(rl, question, choices) {
  return new Promise(resolve => {
    const prompt = () => rl.question(question, answer => {
      const index = Number.parseInt(answer.trim() || '1', 10) - 1;
      if (index >= 0 && index < choices.length) resolve(choices[index]);
      else { console.log(`Choose 1-${choices.length}.`); prompt(); }
    });
    prompt();
  });
}

function confirm(rl, question) {
  return new Promise(resolve => rl.question(question, a => resolve(/^y(es)?$/i.test(a.trim()))));
}

function run(python, args) {
  const result = spawnSync(python[0], [...python[1], ...args], { stdio: 'inherit' });
  if (result.error) fail(result.error.message);
  return result.status;
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  const interactive = process.stdin.isTTY && process.stdout.isTTY;
  const rl = interactive ? readline.createInterface({ input: process.stdin, output: process.stdout }) : null;
  try {
    if (!opts.tool) {
      opts.tool = interactive
        ? await ask(rl, 'Install for which tool?\n  1) Claude Code\n  2) Codex\n  3) Antigravity\n  4) Any other agent (AGENTS.md and .agents/skills)\nChoice [1]: ', TOOLS)
        : 'claude';
    }
    if (!opts.scope) {
      const here = path.resolve(opts.target || process.cwd());
      const home = path.join(os.homedir(), HOMES[opts.tool], 'skills');
      opts.scope = interactive
        ? await ask(rl, `Install where?\n  1) This project: ${here} (full harness)\n  2) ${APP[opts.tool]} for every project: ${home} (portable skills only)\nChoice [1]: `, SCOPES)
        : 'project';
    }
    if (opts.scope === 'project') opts.target = path.resolve(opts.target || process.cwd());

    const skill = opts.scope === 'project'
      ? path.join(opts.target, opts.tool === 'claude' ? '.claude' : '.agents', 'skills', 'harness-workflow', 'SKILL.md')
      : path.join(opts.target || path.join(os.homedir(), HOMES[opts.tool]), 'skills', 'harness-grill', 'SKILL.md');
    const oldLayout = opts.scope === 'project' && fs.existsSync(path.join(opts.target, 'docs', 'harness', 'POLICY.md'));
    if (!opts.update && (oldLayout || fs.existsSync(skill))) {
      opts.update = true;
      console.log('The harness is already installed here: updating it.');
    }

    if (opts.scope === 'project' && opts.enable === null && interactive) {
      const hooks = HOOKS[opts.tool];
      const choices = hooks ? ['rules,hooks', 'rules', ''] : ['rules', ''];
      opts.enable = await ask(rl, 'Turn on now? What you already have in these files stays.\n' +
        (hooks ? `  1) Automatic skills and guards against destructive commands (${RULES[opts.tool]} and ${hooks})\n  2) Automatic skills only\n  3) Nothing, I will do it myself\n`
          : `  1) Automatic skills (${RULES[opts.tool]})\n  2) Nothing, I will do it myself\n`) + 'Choice [1]: ', choices);
    }

    const python = findPython();
    const base = [INSTALLER, '--tool', opts.tool, '--scope', opts.scope];
    if (opts.target) base.push('--target', opts.target);
    if (opts.update) base.push('--update');
    if (opts.enable) base.push('--enable', opts.enable);

    if (run(python, base) !== 0) process.exit(1);  // preview, writes nothing
    if (opts.dryRun) return;
    if (!opts.yes) {
      if (!interactive) { console.log('Preview only. Rerun with --yes to install.'); return; }
      if (!(await confirm(rl, 'Install these files? [y/N]: '))) { console.log('Nothing installed.'); return; }
    }
    if (run(python, [...base, '--apply']) !== 0) process.exit(1);

    if (opts.scope === 'user') {
      console.log(`Next: restart ${APP[opts.tool]} so it loads the new skills.`);
    } else {
      const engine = engineOf(opts.target);
      run(python, ['-B', path.join(opts.target, engine, 'tools', 'validate.py'), '--root', opts.target]);
      const staged = opts.update ? `If files were staged in ${engine}/.state/updates/, merge them. ` : '';
      console.log((opts.enable || '').includes('rules')
        ? `Next: ${staged}Restart ${APP[opts.tool]}, then just say what you want.`
        : `Next: ${staged}To turn on the rules and the guards run this again with --enable rules,hooks, or merge ${engine}/CLAUDE.fragment.md into ${opts.tool === 'claude' ? 'CLAUDE.md' : 'AGENTS.md'} yourself. Then restart ${APP[opts.tool]}.`);
    }
  } finally {
    if (rl) rl.close();
  }
}

main().catch(error => fail(error.message));
