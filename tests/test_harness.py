from pathlib import Path
import contextlib
import importlib.util
import io
import re
import tempfile
import unittest
import json
import hashlib
import shutil
import subprocess
import sys
import os

BASE=Path(__file__).resolve().parents[1]
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod
installer=module('installer',BASE/'tools/install.py')
validator=module('validator',BASE/'payload/.claude/harness/tools/validate.py')
scanner=module('scanner',BASE/'payload/.claude/harness/tools/scan.py')
versioner=module("versioner",BASE/"payload/.claude/harness/tools/version.py")
def snapshot(root):
    return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file()}

class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'repo'
    def seed(self):
        self.root.mkdir()
        (self.root/'record.md').write_text('Synthetic fixture only',encoding='utf-8')
        def record(id,kind,status,links,**kw):
            return dict(id=id,kind=kind,path='record.md',status=status,owner='Test',updated='2026-12-08',links=links,**kw)
        self.records=[
            record('FEAT-001','feature','closed',['REQ-001','TASK-001','EVD-001','CLOSE-001'],revision='fixture-abc123'),
            record('REQ-001','requirement','satisfied',['TASK-001','EVD-001']),
            record('TASK-001','task','done',['REQ-001']),
            record('EVD-001','evidence','recorded',['FEAT-001','REQ-001'],revision='fixture-abc123',result='pass'),
            record('CLOSE-001','closure','accepted',['FEAT-001','EVD-001'],revision='fixture-abc123',decision='accepted')]
        self.save()
    def save(self):
        p=self.root/'docs/.records/registry.json'; p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(json.dumps(dict(schema_version=1,artifacts=self.records)),encoding='utf-8')
    def test_preview_no_writes(self):
        installer.install(BASE/'payload',self.root)
        self.assertFalse(self.root.exists())
    def test_missing_payload_rejected(self):
        with self.assertRaises(ValueError): installer.install(BASE/'nonexistent',self.root,True)
        self.assertFalse(self.root.exists())
    def test_archived_closed_feature_still_checked(self):
        self.seed(); self.records[0]['lifecycle']='archived'; self.save()
        self.assertEqual([],validator.validate(self.root)[0])
        self.records[3]['result']='fail'; self.save()
        self.assertTrue(validator.validate(self.root)[0])
    def test_install_and_repeat_preserve_bytes(self):
        installer.install(BASE/'payload',self.root,True)
        before=snapshot(self.root)
        self.assertEqual(0,installer.install(BASE/'payload',self.root,True))
        self.assertEqual(before,snapshot(self.root))
        self.assertEqual([],validator.validate(self.root)[0])
    def test_conflict_aborts_before_writing(self):
        self.root.mkdir(); p=self.root/'.claude/harness/checks.json'; p.parent.mkdir(parents=True)
        p.write_text('existing user content')
        before=snapshot(self.root)
        with self.assertRaises(ValueError): installer.install(BASE/'payload',self.root,True)
        self.assertEqual(before,snapshot(self.root))
    def test_valid_closure_and_read_only(self):
        self.seed(); before=snapshot(self.root)
        self.assertEqual([],validator.validate(self.root)[0]); self.assertEqual(before,snapshot(self.root))
    def test_stale_evidence_rejected(self):
        self.seed(); self.records[3]['revision']='older'; self.save()
        self.assertTrue(validator.validate(self.root)[0])
    def test_failed_evidence_rejected(self):
        self.seed(); self.records[3]['result']='fail'; self.save()
        self.assertTrue(validator.validate(self.root)[0])
    def test_missing_coverage_rejected(self):
        self.seed(); self.records[1]['links']=['TASK-001']; self.save()
        self.assertTrue(validator.validate(self.root)[0])
    def test_unknown_reference_rejected(self):
        self.seed(); self.records[2]['links']=['REQ-999']; self.save()
        self.assertTrue(validator.validate(self.root)[0])
    def test_duplicate_rejected(self):
        self.seed(); self.records.append(self.records[1]); self.save()
        self.assertTrue(validator.validate(self.root)[0])
    def test_unsafe_path_rejected(self):
        self.seed(); self.records[0]['path']='../outside.md'; self.save()
        self.assertTrue(validator.validate(self.root)[0])
    def test_unaccepted_closure_rejected(self):
        self.seed(); self.records[4]['status']='draft'; self.save()
        self.assertTrue(validator.validate(self.root)[0])
    def test_unfilled_placeholder_rejected(self):
        self.seed()
        (self.root/'record.md').write_text('Observed: '+validator.PLACEHOLDER,encoding='utf-8')
        self.assertTrue(any('placeholder' in e for e in validator.validate(self.root)[0]))
    def link_or_skip(self,link,target):
        try: link.symlink_to(target,target_is_directory=True); return
        except (OSError,NotImplementedError): pass
        try:  # Windows without symlink privilege: a directory junction needs none
            import _winapi; _winapi.CreateJunction(str(target),str(link))
        except (ImportError,OSError): self.skipTest('link creation not permitted')
    def test_link_above_target_allowed(self):
        real=Path(self.temp.name)/'real'; real.mkdir()
        alias=Path(self.temp.name)/'alias'; self.link_or_skip(alias,real)
        self.assertGreater(installer.install(BASE/'payload',alias/'repo',True),0)
        self.assertTrue((real/'repo/.claude/harness/POLICY.md').is_file())
    def test_link_inside_target_refused(self):
        self.root.mkdir(); outside=Path(self.temp.name)/'outside'; outside.mkdir()
        self.link_or_skip(self.root/'.claude',outside)
        with self.assertRaises(ValueError): installer.install(BASE/'payload',self.root,True)
        self.assertEqual([],list(outside.iterdir()))
    def test_skill_frontmatter(self):
        skills=list((BASE/'payload/.claude/skills').glob('*/SKILL.md'))
        self.assertEqual(20,len(skills))
        for p in skills:
            text=p.read_text(encoding='utf-8'); front=text.split('---',2)[1]
            self.assertTrue(text.startswith('---\n'))
            self.assertIn('name: '+p.parent.name+'\n',front)
            self.assertIn('description: "Use when ',front)
            self.assertGreater(len(text.split('---',2)[2].strip()),100)

    def test_agents_return_contract(self):
        agents=sorted((BASE/'payload/.claude/agents').glob('*.md'))
        self.assertEqual(['harness-critic','harness-explorer','harness-implementer','harness-planner','harness-reviewer'],[p.stem for p in agents])
        for p in agents:
            text=p.read_text(encoding='utf-8'); front=text.split('---',2)[1]
            self.assertIn('name: '+p.stem+'\n',front)
            self.assertIn('description: "Use when ',front)
            body=text.split('---',2)[2]
            for marker in ('HARNESS-RESULT','END-HARNESS-RESULT','result_file:','status:','next_action:','cannot start other subagents'):
                self.assertIn(marker,body,f'{p.name} lacks {marker}')
    def test_m5_antigravity_stop_ignores_nonidle_and_bounds_execution(self):
        self.checks(self.py_check('intentional','raise SystemExit(1)',on=['stop']))
        event = dict(hookEventName='Stop',conversationId='m5',terminationReason='NO_TOOL_CALL',
                     fullyIdle=False,executionNum=0,continuationActive=False)
        skipped = self.check_cli('--hook',stdin=json.dumps(event))
        self.assertEqual('',skipped.stdout)
        self.assertFalse((self.root/'.claude/harness/.state/check-state.json').exists())
        event['fullyIdle'] = True
        for number,want in enumerate(('continue','continue','stop','stop')):
            event['executionNum'] = number
            result = self.check_cli('--hook',stdin=json.dumps(event))
            self.assertEqual(want,json.loads(result.stdout)['decision'])

    def test_m5_checks_run_in_declared_package_directory(self):
        self.checks(self.py_check('pkg',"from pathlib import Path; assert Path.cwd().name == 'package'",
                                  cwd='apps/package'))
        (self.root/'apps/package').mkdir(parents=True)
        self.assertEqual(0,self.check_cli('--strict').returncode)
        self.checks(self.py_check('outside','pass',cwd='..'))
        self.assertNotEqual(0,self.check_cli('--strict').returncode)
        self.assertTrue(validator.check_checks(self.root))

    def test_m5_profiles_read_only_and_include_dependents(self):
        def put(relative,text):
            path = self.root/relative
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(text,encoding='utf8')
        put('libs/core/package.json',json.dumps({'name':'core','scripts':{'test':'never execute; exit 2'}}))
        put('apps/web/package.json',json.dumps({'name':'web','dependencies':{'core':'workspace:*'}}))
        put('.github/workflows/ci.yml','jobs:\n  app:\n    steps:\n      - run: npm test\n        working-directory: apps/web\n')
        before = snapshot(self.root)
        tool = BASE/'payload/.claude/harness/tools/project_profile.py'
        def detect(root,*args):
            result = subprocess.run([sys.executable,'-B',str(tool),'--root',str(root),*args],
                                    capture_output=True,text=True,check=True,timeout=30)
            return json.loads(result.stdout)
        report = detect(self.root,'--changed','libs/core/index.js')
        self.assertEqual('monorepo',report['profile'])
        self.assertEqual(['apps/web','libs/core'],report['affected'])
        self.assertTrue(any(c['command']=='npm test' and c['cwd']=='apps/web' for c in report['commands']))
        self.assertEqual(before,snapshot(self.root))
        put('docs-only/README.md','# Docs')
        put('unknown/program.xyz','unknown language')
        self.assertEqual('documentation',detect(self.root/'docs-only')['profile'])
        self.assertEqual('custom',detect(self.root/'unknown')['profile'])

    def test_m5_scan_distinguishes_filename_from_proven_move(self):
        self.seed()
        old = self.root/'record.md'
        old.replace(self.root/'moved.md')
        (self.root/'other').mkdir()
        (self.root/'other/record.md').write_text('different file')
        missing = scanner.scan(self.root)['missing'][0]
        self.assertEqual(['other/record.md'],missing['candidates'])
        self.assertIsNone(missing['confirmed_move'])
        if not shutil.which('git'):
            return
        def git(*args):
            return subprocess.check_output(['git','-C',str(self.root),*args],stderr=subprocess.PIPE)
        git('init','-q')
        (self.root/'moved.md').replace(old)
        git('add','.')
        git('-c','user.name=M5','-c','user.email=m5@example.invalid','-c','commit.gpgsign=false','commit','-qm','baseline')
        base = git('rev-parse','HEAD').decode().strip()
        (self.root/'correct').mkdir()
        old.replace(self.root/'correct/record.md')
        missing = scanner.scan(self.root,base)['missing'][0]
        self.assertEqual('correct/record.md',missing['confirmed_move'])
        (self.root/'other/record.md').write_bytes((self.root/'correct/record.md').read_bytes())
        self.assertIsNone(scanner.scan(self.root,base)['missing'][0]['confirmed_move'])

    def test_scan_missing_and_unregistered_read_only(self):
        self.seed()
        (self.root/'docs/specs').mkdir(parents=True); (self.root/'docs/specs/record.md').write_text('moved',encoding='utf-8')
        (self.root/'record.md').unlink(); (self.root/'docs/new-spec.md').write_text('new',encoding='utf-8')
        before=snapshot(self.root)
        report=scanner.scan(self.root)
        self.assertEqual(before,snapshot(self.root))
        self.assertEqual(['docs/specs/record.md'],report['missing'][0]['candidates'])
        self.assertIn('docs/new-spec.md',report['unregistered'])
        self.assertNotIn('docs/.records/registry.json',report['unregistered'])
    def test_scan_git_changes_and_stale(self):
        if not shutil.which('git'): self.skipTest('git not installed')
        self.seed()
        def run(*a): subprocess.run(['git','-C',str(self.root),'-c','user.name=t','-c','user.email=t@t',*a],check=True,capture_output=True)
        run('init','-q'); run('add','-A'); run('commit','-qm','base')
        base=subprocess.run(['git','-C',str(self.root),'rev-parse','HEAD'],capture_output=True,text=True).stdout.strip()
        self.records[0]['revision']=base; self.save(); run('add','-A'); run('commit','-qm','rev')
        run('mv','record.md','renamed.md'); (self.root/'app.py').write_text('x=1',encoding='utf-8')
        report=scanner.scan(self.root,since=base)
        renamed=[c for c in report['changed'] if c['status']=='R']
        self.assertEqual('record.md -> renamed.md',renamed[0]['path'])
        self.assertIn('FEAT-001',renamed[0]['ids'])
        self.assertIn('app.py',[c['path'] for c in report['changed'] if c['status']=='?'])
        self.assertEqual(['FEAT-001'],[s['id'] for s in report['stale']])
        self.assertEqual('error',scanner.scan(self.root,since='--output=x')['changed'][0]['status'])
    def test_guides_cover_every_command(self):
        skills={p.parent.name for p in (BASE/'payload/.claude/skills').glob('*/SKILL.md')}
        for name in ('GUIDE.en.md','GUIDE.ar.md'):
            text=(BASE/'payload/.claude/harness'/name).read_text(encoding='utf-8')
            missing=[s for s in skills if '/'+s not in text]
            self.assertEqual([],missing,f'{name} does not mention {missing}')
    def test_m5_preview_reports_every_conflict_without_writes(self):
        source = Path(self.temp.name)/'sample'
        source.mkdir()
        self.root.mkdir()
        for name in ('a.md','b.md'):
            (source/name).write_text('payload')
            (self.root/name).write_text('custom')
        (source/'c.md').write_text('addition')
        before = snapshot(self.root)
        with self.assertRaisesRegex(ValueError,r'(?s)a.md.*b.md'):
            installer.install(source,self.root)
        self.assertEqual(before,snapshot(self.root))

    def test_m5_capabilities_report_does_not_claim_runtime(self):
        install = BASE/'tools/install.py'
        for tool in ('claude','codex','antigravity','any'):
            result = subprocess.run([sys.executable,'-B',str(install),'--capabilities','--tool',tool,
                                     '--target',str(self.root)],capture_output=True,text=True,check=True)
            profile = json.loads(result.stdout)
            self.assertEqual(tool,profile['tool'])
            self.assertEqual('unverified',profile['runtime'])
            self.assertEqual(tool in ('claude','antigravity'),profile['hook_template'] is not None)
            self.assertTrue(profile['manual_entry'])
        self.assertFalse(self.root.exists())

    def test_m5_rollback_preserves_customizations(self):
        source = Path(self.temp.name)/'fixture'/'payload'
        source.mkdir(parents=True)
        managed = source/'managed.md'
        managed.write_bytes(b'original\r\n')
        custom = source/'custom.md'
        custom.write_text('base')
        installer.install(source,self.root,True)
        (self.root/'custom.md').write_text('local customization')
        known = source.parent/'tools/known_hashes.json'
        known.parent.mkdir()
        known.write_text(json.dumps({'managed.md':[installer.digest(managed.read_bytes())]}))
        managed.write_text('upgrade')
        custom.write_text('upstream change')
        (source/'new.md').write_text('added')
        self.assertEqual(2,installer.install(source,self.root,True,update=True))
        journal = next((self.root/'.claude/harness/.state/updates').iterdir())
        self.assertEqual(0,installer.install(source,self.root,True,update=True))
        before = snapshot(self.root)
        self.assertEqual(2,installer.rollback(self.root,journal.name))
        self.assertEqual(before,snapshot(self.root))
        (self.root/'new.md').write_text('edit after update')
        with self.assertRaises(ValueError):
            installer.rollback(self.root,journal.name,True)
        self.assertEqual('upgrade',(self.root/'managed.md').read_text())
        (self.root/'new.md').write_text('added')
        self.assertEqual(2,installer.rollback(self.root,journal.name,True))
        self.assertEqual(b'original\r\n',(self.root/'managed.md').read_bytes())
        self.assertEqual('local customization',(self.root/'custom.md').read_text())
        self.assertFalse((self.root/'new.md').exists())
        self.assertEqual(0,installer.rollback(self.root,journal.name,True))

    def test_update_replaces_untouched_keeps_changed(self):
        from unittest import mock
        installer.install(BASE/'payload',self.root,True)
        h=self.root/'.claude/harness'
        old=b'old harness policy\n'
        (h/'POLICY.md').write_bytes(old)                      # an older, untouched harness version
        (h/'WORKFLOW.md').write_text('project edits\n',encoding='utf-8')  # changed by the project
        (h/'checks.json').write_text('{"project":"data"}',encoding='utf-8')
        (h/'GUIDE.en.md').write_bytes((BASE/'payload/.claude/harness/GUIDE.en.md').read_bytes().replace(b'\n',b'\r\n'))  # CRLF copy
        (self.root/'.claude/skills/harness-bug/SKILL.md').unlink()
        with self.assertRaises(ValueError) as ctx: installer.install(BASE/'payload',self.root,True)
        self.assertIn('--update',str(ctx.exception))
        known={'.claude/harness/POLICY.md':{installer.digest(old)}}
        with mock.patch.object(installer,'load_known',return_value=known):
            before=snapshot(self.root)
            installer.install(BASE/'payload',self.root,False,update=True)
            self.assertEqual(before,snapshot(self.root))       # preview writes nothing
            installer.install(BASE/'payload',self.root,True,update=True)
        current=lambda rel:(BASE/'payload'/rel).read_bytes()
        self.assertEqual(current('.claude/harness/POLICY.md'),(h/'POLICY.md').read_bytes())
        self.assertEqual('project edits\n',(h/'WORKFLOW.md').read_text(encoding='utf-8'))
        self.assertEqual('{"project":"data"}',(h/'checks.json').read_text(encoding='utf-8'))
        self.assertIn(b'\r\n',(h/'GUIDE.en.md').read_bytes())  # same content, left alone
        self.assertTrue((self.root/'.claude/skills/harness-bug/SKILL.md').is_file())
        staging=next((self.root/'.claude/harness/.state/updates').iterdir())
        self.assertEqual(old,(staging/'backup/.claude/harness/POLICY.md').read_bytes())
        self.assertEqual(current('.claude/harness/WORKFLOW.md'),(staging/'new/.claude/harness/WORKFLOW.md').read_bytes())
        self.assertIn('.claude/harness/WORKFLOW.md',(staging/'README.md').read_text(encoding='utf-8'))
        self.assertFalse((staging/'new/.claude/harness/checks.json').exists())
        with mock.patch.object(installer,'load_known',return_value=known):
            self.assertEqual(0,installer.install(BASE/'payload',self.root,True,update=True))
        self.assertEqual(1,len(list((self.root/'.claude/harness/.state/updates').iterdir())))  # nothing staged twice
    def test_known_hashes_cover_current_payload(self):
        known=installer.load_known(BASE/'payload')
        for p in (BASE/'payload').rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts:
                rel=p.relative_to(BASE/'payload').as_posix()
                self.assertIn(installer.digest(p.read_bytes()),known.get(rel,()),f'{rel}: run python tools/build_known_hashes.py')
    def test_npx_cli_switches_to_update(self):
        installer.install(BASE/'payload',self.root,True)
        result=self.npx_cli('--target',str(self.root),'--yes')
        self.assertEqual(0,result.returncode,result.stderr)
        self.assertIn('already installed',result.stdout)
        self.assertIn('UPDATE',result.stdout)
    def test_codex_project_install(self):
        installer.install(BASE/'payload',self.root,True,'codex','project')
        self.assertTrue((self.root/'.agents/skills/harness-release/SKILL.md').is_file())
        self.assertTrue((self.root/'.agents/harness/tools/validate.py').is_file())
        self.assertFalse((self.root/'.claude').exists())
    def test_antigravity_project_install(self):
        installer.install(BASE/'payload',self.root,True,'antigravity','project')
        self.assertTrue((self.root/'.agents/skills/harness-workflow/SKILL.md').is_file())
        self.assertFalse((self.root/'.claude').exists())
        mapped=set(installer.ANTIGRAVITY_TOOLS.values())
        agents=sorted((self.root/'.agents/agents').glob('*.md'))
        self.assertEqual(len(list((BASE/'payload/.claude/agents').glob('*.md'))),len(agents))
        for agent in agents:
            text=agent.read_text(encoding='utf-8'); head=text.split('---')[1]
            self.assertIn('subagent: true',head); self.assertIn('mainAgent: false',head)
            self.assertNotIn('.claude/',text)
            for line in head.splitlines():
                if line.startswith('tools:'):
                    self.assertLessEqual({t.strip() for t in line[6:].strip(' []').split(',')},mapped)
        workflow=(self.root/'.agents/skills/harness-workflow/SKILL.md').read_text(encoding='utf-8')
        self.assertNotIn('.claude/skills/',workflow)
        self.assertEqual(0,installer.install(BASE/'payload',self.root,True,'antigravity','project',update=True))
        self.assertFalse((self.root/'.agents/harness/.state/updates').exists())  # transformed files are known, nothing staged
        with self.assertRaises(ValueError): installer.antigravity_agent('---\nname: x\ntools: Read, Teleport\n---\nbody\n')
    def test_any_agent_install(self):
        installer.install(BASE/'payload',self.root,True,'any','project')
        self.assertTrue((self.root/'.agents/skills/harness-workflow/SKILL.md').is_file())
        self.assertTrue((self.root/'.agents/harness/AGENTS-COMPAT.md').is_file())
        self.assertFalse((self.root/'.claude').exists()); self.assertFalse((self.root/'.agents/agents').exists())
        for p in (self.root/'.agents').rglob('SKILL.md'): self.assertNotIn('.claude/skills/',p.read_text(encoding='utf-8'))
        installer.install(BASE/'payload',self.root,True,'any','project',update=True)
        self.assertFalse((self.root/'.agents/harness/.state/updates').exists())
        installer.install(BASE/'payload',self.root/'home',True,'any','user')
        self.assertTrue((self.root/'home/skills/harness-grill/SKILL.md').is_file())
        with self.assertRaisesRegex(ValueError,'"any"'): installer.install(BASE/'payload',self.root,False,'cursor','project')
    def test_skills_follow_the_open_format(self):
        for p in (BASE/'payload/.claude/skills').glob('*/SKILL.md'):
            head=p.read_text(encoding='utf-8').split('---')[1]
            fields=dict(l.split(': ',1) for l in head.strip().splitlines())
            self.assertEqual(p.parent.name,fields['name']); self.assertRegex(fields['name'],r'^[a-z0-9]+(-[a-z0-9]+)*$')
            self.assertLessEqual(len(fields['name']),64); self.assertTrue(0<len(fields['description'])<=1024)
        self.assertLess((BASE/'payload/.claude/harness/CLAUDE.fragment.md').stat().st_size,8192)
    def test_antigravity_user_scope(self):
        home=self.root/'.gemini/config'
        installer.install(BASE/'payload',home,True,'antigravity','user')
        self.assertEqual(sorted(installer.PORTABLE_SKILLS),sorted(p.name for p in (home/'skills').iterdir()))
        self.assertEqual('.gemini/config',installer.USER_HOME['antigravity'])
    def test_antigravity_hooks_template(self):
        data=json.loads((BASE/'payload/.claude/harness/hooks.antigravity.json').read_text(encoding='utf-8'))
        self.assertEqual({'harness-guard','harness-session','harness-checks'},set(data))
        guard=data['harness-guard']['PreToolUse'][0]
        self.assertEqual({'edit_file','write_file','run_command'},set(guard['matcher'].split('|')))
        self.assertIn('hooks.py guard',guard['hooks'][0]['command'])
        self.assertIn('hooks.py session-start',data['harness-session']['SessionStart'][0]['command'])
        self.assertIn('check.py --hook',data['harness-checks']['Stop'][0]['command'])
        for entry in data.values():
            for items in entry.values():
                for item in items:
                    for h in item.get('hooks',[item]):
                        self.assertEqual('command',h['type']); self.assertIsInstance(h['command'],str)
                        self.assertTrue(0<h['timeout']<=900)
    def test_protected_matches_ask_rules(self):
        hooks_mod=module('hooks_p',BASE/'payload/.claude/harness/tools/hooks.py')
        settings=json.loads((BASE/'payload/.claude/harness/settings.harness.json').read_text(encoding='utf-8'))
        ask={r[len('Edit(/'):-1] for r in settings['permissions']['ask'] if r.startswith('Edit(')}
        self.assertEqual(ask|{'.agents/hooks.json'},set(hooks_mod.PROTECTED))
    def test_user_scope_installs_portable_skills_only(self):
        installer.install(BASE/'payload',self.root,True,'claude','user')
        self.assertEqual(sorted(installer.PORTABLE_SKILLS),sorted(p.name for p in (self.root/'skills').iterdir()))
        self.assertEqual(['skills'],[p.name for p in self.root.iterdir()])
    def test_project_scope_needs_target_and_known_options(self):
        with self.assertRaises(ValueError): installer.install(BASE/'payload',None,False,'claude','project')
        with self.assertRaises(ValueError): installer.install(BASE/'payload',self.root,False,'cursor','project')
        with self.assertRaises(ValueError): installer.install(BASE/'payload',self.root,False,'claude','global')
    def test_planning_uses_plan_mode_and_choices(self):
        skills=BASE/'payload/.claude/skills'
        plan=(skills/'harness-plan/SKILL.md').read_text(encoding='utf-8')
        for marker in ('EnterPlanMode','ExitPlanMode','plan-review.md','approval'):
            self.assertIn(marker,plan)
        grill=(skills/'harness-grill/SKILL.md').read_text(encoding='utf-8')
        for marker in ('AskUserQuestion','multiSelect','(Recommended)','numbered options'):
            self.assertIn(marker,grill)
        self.assertTrue((BASE/'payload/.claude/harness/templates/plan-review.md').is_file())
        for agent in ('harness-planner','harness-critic'):
            self.assertIn('content:',(BASE/'payload/.claude/agents'/f'{agent}.md').read_text(encoding='utf-8'))
    def test_portable_skills_exist(self):
        for name in installer.PORTABLE_SKILLS:
            self.assertTrue((BASE/'payload/.claude/skills'/name/'SKILL.md').is_file())
    def test_next_version_by_class(self):
        nv=versioner.next_version
        self.assertEqual('2.0.0',nv('1.4.2','major'))
        self.assertEqual('1.5.0',nv('1.4.2','feature'))
        self.assertEqual('1.4.3',nv('1.4.2','small'))
        self.assertEqual('1.4.2',nv('1.4.2','chore'))
        self.assertEqual('0.4.0',nv('0.3.7','major'))
        self.assertEqual('0.3.8',nv('0.3.7','feature'))
        with self.assertRaises(ValueError): nv('1.4','small')
        with self.assertRaises(ValueError): nv('1.4.2','huge')
    def test_find_versions_reports_every_source(self):
        self.root.mkdir(); (self.root/'src').mkdir()
        (self.root/'package.json').write_text('{"version":"1.2.0"}',encoding='utf-8')
        (self.root/'src/App.csproj').write_text('<Project><PropertyGroup><Version>1.3.0</Version></PropertyGroup></Project>',encoding='utf-8')
        self.assertEqual([('package.json','1.2.0'),('src/App.csproj','1.3.0')],versioner.find_versions(self.root))
    def release(self,**kw):
        base=dict(id='REL-001',kind='release',path='record.md',status='released',owner='Test',updated='2026-12-09',
                  version='1.1.0',revision='fixture-abc123',links=['FEAT-001'])
        base['class']='feature'; base.update(kw); return base
    def test_valid_release_passes(self):
        self.seed(); self.records.append(self.release()); self.save()
        self.assertEqual([],validator.validate(self.root)[0])
    def bug(self,**kw):
        base=dict(id='BUG-001',kind='bug',path='record.md',status='open',owner='Test',updated='2026-12-10',severity='high',links=[])
        base.update(kw); return base
    def evidence_for_bug(self,**kw):
        base=dict(id='EVD-900',kind='evidence',path='record.md',status='recorded',owner='Test',updated='2026-12-10',
                  revision='fix-123',result='pass',links=['BUG-001'])
        base.update(kw); return base
    def test_m4_critical_bug_requires_independent_review(self):
        self.seed()
        self.records.clear()
        bug = self.bug(status='closed',revision='abc',links=['EVD-900'],decision='accepted',
                       severity='critical',change_kind='behavior',risk_factors=[],workflow='strict')
        evidence = self.evidence_for_bug(revision='abc')
        evidence.update(evidence_type='regression-test', command=['python','suite.py'], exit_code=0,
                        test_id='regression', scope=['price.py'], source='local')
        integration = dict(evidence,id='EVD-901',evidence_type='integration-test',test_id='combined')
        self.records.extend([bug,evidence,integration])
        bug['links'].append('EVD-901')
        self.save()
        rev = validator.snapshot(self.root)
        for record in self.records:
            record['revision'] = rev
        self.assertTrue(any('engineering review' in error for error in self.m4_save_validate()))
        bug['review'] = dict(mode='independent',reviewer='second engineer',task_ids=[],findings=[],
                             integration_evidence='EVD-901')
        self.assertEqual([],self.m4_save_validate())

    def test_m4_closure_checks_integrated_review_and_findings(self):
        self.seed()
        feature,req,task,evidence,closure = self.records
        feature.update(change_kind='maintenance',workflow='strict',risk_factors=['public-contract'])
        task.update(change_kind='maintenance',workflow='standard',risk_factors=[],
                    acceptance=['existing contract still works'],verification=['python','suite.py'])
        evidence.update(evidence_type='integration-test',command=['python','suite.py'],
                        exit_code=0,test_id='integration',scope=['price.py'],source='local')
        closure['blocking_findings'] = []
        review = dict(task_ids=['TASK-001'],mode='self',findings=[
            dict(id='R-01',severity='high',status='disputed',reason='zero must remain valid')])
        closure['review'] = review
        self.save()
        rev = validator.snapshot(self.root)
        for record in (feature, evidence, closure):
            record['revision'] = rev
        self.save()
        self.assertTrue(any('engineering review' in error for error in validator.validate(self.root)[0]))
        review.update(mode='human',integration_evidence='EVD-001',reviewer='maintainer')
        self.assertTrue(any('engineering review' in error for error in self.m4_save_validate()))
        review['findings'][0]['evidence'] = 'EVD-001'
        self.assertEqual([], self.m4_save_validate())
        previous = {key:task.pop(key) for key in ('workflow','change_kind','risk_factors')}
        self.assertTrue(any('missing task workflow' in error for error in self.m4_save_validate()))
        task.update(previous)
        review['findings'].append(dict(id='R-02',severity='high',status='fix-pending'))
        self.assertTrue(any('engineering review' in error for error in self.m4_save_validate()))

    def m4_save_validate(self):
        self.save()
        return validator.validate(self.root)[0]

    def test_m4_tdd_requires_behavior_failure_and_current_pass(self):
        self.seed()
        task = next(a for a in self.records if a['kind']=='task')
        task.update(change_kind='behavior',workflow='standard',risk_factors=[],
                    acceptance=['reject negative quantity'],verification=['python','-m','unittest'],
                    links=['REQ-001','EVD-011','EVD-012'])
        common = dict(kind='evidence',path='record.md',status='recorded',owner='Test',
                      updated='2026-12-10',links=['TASK-001'],test_id='test_reject_negative',
                      command=task['verification'],source='local',scope=['price.py'],evidence_type='regression-test')
        red = dict(common,id='EVD-011',test_phase='red',result='fail',failure_kind='environment',
                   exit_code=1,revision='sha256:'+'1'*64)
        green = dict(common,id='EVD-012',test_phase='green',result='pass',
                     exit_code=0,revision='sha256:'+'2'*64)
        self.records.extend([red,green])
        self.records[0]['revision'] = green['revision']
        self.save()
        self.assertTrue(any('red/green' in error for error in validator.validate(self.root)[0]))
        red['failure_kind'] = 'expected-behavior'
        red['observed_failure'] = 'negative quantity did not raise ValueError'
        self.save()
        self.assertFalse(any('red/green' in error for error in validator.validate(self.root)[0]))
        green['test_id'] = 'different_test'
        self.save()
        self.assertTrue(any('red/green' in error for error in validator.validate(self.root)[0]))

    def test_m4_fixture_detects_behavior_regression_and_combined_contract_failures(self):
        self.root.mkdir()
        (self.root/'billing.py').write_text(
            'def total(qty): return 100 * qty\ndef amount(qty): return total(qty) / 100\n')
        suite = self.root/'unit_cases.py'
        suite.write_text('''import unittest
from billing import total, amount

class Units(unittest.TestCase):
    def test_negative_is_rejected(self):
        with self.assertRaises(ValueError):
            total(-1)

    def test_zero_stays_valid(self):
        self.assertEqual(0, total(0))

    def test_amount_is_in_dollars(self):
        self.assertEqual(2, amount(2))
''')
        def run(module):
            return subprocess.run([sys.executable,'-B','-m','unittest','-v',module],cwd=self.root,
                                  capture_output=True,text=True,timeout=30)
        red = run('unit_cases')
        self.assertEqual(1,red.returncode)
        self.assertIn('ValueError not raised',red.stderr)
        billing = self.root/'billing.py'
        fixed = ('def total(qty):\n    if qty < 0: raise ValueError()\n    return 100 * qty\n'
                 'def amount(qty): return total(qty) / 100\n')
        billing.write_text(fixed)
        green = run('unit_cases')
        self.assertEqual(0,green.returncode,green.stderr)
        billing.write_text(fixed.replace('qty < 0','qty <= 0'))
        mutated = run('unit_cases')
        self.assertNotEqual(0,mutated.returncode)
        self.assertIn('ERROR: test_zero_stays_valid',mutated.stderr)
        billing.write_text(fixed)
        (self.root/'consumer.py').write_text(
            'from billing import amount\ndef invoice(qty): return amount(qty) / 100\n'
            'def refund(qty): return -amount(qty) / 100\n')
        (self.root/'integration_cases.py').write_text('''import unittest
from consumer import invoice, refund

class Integration(unittest.TestCase):
    def test_invoice_dollars(self):
        self.assertEqual(2, invoice(2))

    def test_refund_dollars(self):
        self.assertEqual(-2, refund(2))
''')
        self.assertEqual(0,run('unit_cases').returncode)
        integrated = run('integration_cases')
        self.assertEqual(1,integrated.returncode)
        self.assertIn('FAIL: test_invoice_dollars',integrated.stderr)
        self.assertIn('FAIL: test_refund_dollars',integrated.stderr)
        consumer = self.root/'consumer.py'
        consumer.write_text(consumer.read_text().replace(' / 100',''))
        self.assertEqual(0,run('integration_cases').returncode)

    def test_m4_risk_route_is_independent_of_release_class(self):
        self.seed()
        self.records[0]['status'] = 'draft'
        task = next(record for record in self.records if record['kind']=='task')
        task.update(change_kind='behavior',risk_factors=['data-loss'],workflow='fast')
        task['class'] = 'small'
        self.save()
        self.assertTrue(any('requires strict workflow' in error for error in validator.validate(self.root)[0]))
        task['workflow'] = 'strict'
        self.save()
        self.assertEqual([],validator.validate(self.root)[0])
        task.update(change_kind='documentation',risk_factors=[],workflow='fast')
        self.save()
        self.assertEqual([],validator.validate(self.root)[0])

    def test_m2_strict_bug_evidence_and_snapshot(self):
        self.seed()
        self.records.clear()
        bug = self.bug(status='closed',revision='abc',links=['EVD-900'],decision='accepted')
        evidence = self.evidence_for_bug(revision='abc')
        self.records += [bug,evidence]
        self.save()
        self.assertTrue(validator.validate(self.root, strict=True)[0])
        source = self.root/'price.py'
        source.write_text('fixed')
        revision = validator.snapshot(self.root)
        bug['revision'] = evidence['revision'] = revision
        evidence.update(evidence_type='lint', command=['python','suite.py'], exit_code=0,
                        test_id='test_price', scope=['price.py'], source='local')
        self.save()
        self.assertTrue(validator.validate(self.root, strict=True)[0])
        evidence['evidence_type'] = 'regression-test'
        self.save()
        self.assertEqual([], validator.validate(self.root, strict=True)[0])
        (self.root/'record.md').write_text('updated report')
        self.assertEqual([], validator.validate(self.root, strict=True)[0])
        source.write_text('changed')
        self.assertTrue(validator.validate(self.root, strict=True)[0])

    def test_m2_strict_feature_blocks_open_findings(self):
        self.seed()
        revision = validator.snapshot(self.root)
        for record in self.records:
            if 'revision' in record:
                record['revision'] = revision
            if record['kind'] == 'evidence':
                record.update(evidence_type='acceptance-test',command=['python','suite.py'],
                              exit_code=0,test_id='case',source='local',scope=['price.py'])
            if record['kind'] == 'closure':
                record['blocking_findings'] = ['REVIEW-1']
        self.save()
        self.assertTrue(validator.validate(self.root,strict=True)[0])
        next(a for a in self.records if a['kind']=='closure')['blocking_findings'] = []
        self.save()
        self.assertEqual([],validator.validate(self.root,strict=True)[0])

    def test_m2_baseline_preserves_unchanged_history(self):
        if not shutil.which('git'):
            self.skipTest('git not installed')
        self.seed()
        def git(*args):
            return subprocess.check_output(['git','-C',str(self.root),*args],stderr=subprocess.PIPE)
        git('init','-q')
        git('add','.')
        git('-c','user.name=M2','-c','user.email=m2@example.invalid','-c','commit.gpgsign=false',
            'commit','-qm','historical')
        base = git('rev-parse','HEAD').decode().strip()
        self.assertEqual([], validator.validate(self.root,strict=True,base=base)[0])
        self.records[-2]['source'] = 'changed evidence'
        self.save()
        self.assertTrue(validator.validate(self.root,strict=True,base=base)[0])

    def test_committed_closure_stays_valid_after_later_edits(self):
        if not shutil.which('git'):
            self.skipTest('git not installed')
        self.seed()
        source=self.root/'price.py'; source.write_text('fixed')
        bug=self.bug(status='closed',links=['EVD-900'],decision='accepted',revision='x')
        evidence=self.evidence_for_bug(revision='x')
        evidence.update(evidence_type='regression-test',command=['python','suite.py'],exit_code=0,
                        test_id='t',scope=['price.py'],source='local')
        self.records+=[bug,evidence]; self.save()
        bug['revision']=evidence['revision']=validator.snapshot(self.root); self.save()
        def git(*args): subprocess.run(['git','-C',str(self.root),*args],check=True,capture_output=True)
        git('init','-q'); git('add','.')
        source.write_text('edited before the closure is committed')
        self.assertTrue(any('BUG-001: revision' in e for e in validator.validate(self.root)[0]))
        git('-c','user.name=t','-c','user.email=t@example.invalid','-c','commit.gpgsign=false','commit','-qm','closed')
        source.write_text('a later change')
        self.assertEqual([],validator.validate(self.root)[0])
        self.assertTrue(validator.validate(self.root,strict=True)[0])  # strict still needs an explicit --base
        evidence['scope']=['other.py']; self.save()
        self.assertTrue(any('BUG-001: revision' in e for e in validator.validate(self.root)[0]))
    def test_f_strings_work_before_python_3_12(self):
        import tokenize
        if not hasattr(tokenize,'FSTRING_START'): self.skipTest('this Python would refuse the file itself')
        for path in [*(BASE/'payload').rglob('*.py'),*(BASE/'tools').glob('*.py')]:
            stack=[]
            with path.open('rb') as handle:
                for token in tokenize.tokenize(handle.readline):
                    if token.type==tokenize.FSTRING_START: stack.append(token.string.lstrip('rRbBfFuU'))
                    elif token.type==tokenize.FSTRING_END: stack.pop()
                    elif token.type==tokenize.STRING and stack:
                        self.assertNotIn(stack[-1],token.string,f'{path.name}:{token.start[0]} reuses the f-string quote')
    def test_m2_missing_link_reports_error(self):
        self.seed()
        self.records.append(self.bug(status='closed',revision='abc',links=['EVD-999']))
        self.save()
        errors,_ = validator.validate(self.root)
        self.assertTrue(any('unknown link EVD-999' in error for error in errors))

    def test_bug_lifecycle_valid(self):
        self.seed(); self.records.append(self.bug()); self.save()
        self.assertEqual([],validator.validate(self.root)[0])
        shutil.rmtree(self.root)
        self.seed(); self.records+= [self.bug(status='closed',revision='fix-123',links=['EVD-900']),self.evidence_for_bug()]; self.save()
        self.assertEqual([],validator.validate(self.root)[0])
    def test_bug_rules_rejected(self):
        cases=[([self.bug(severity='urgent')],'severity'),
               ([self.bug(status='fixed')],'revision'),
               ([self.bug(status='closed',revision='fix-123')],'passing evidence'),
               ([self.bug(status='closed',revision='fix-999',links=['EVD-900']),self.evidence_for_bug()],'passing evidence'),
               ([self.bug(status='closed',revision='fix-123',links=['EVD-900']),self.evidence_for_bug(result='fail')],'passing evidence'),
               ([self.bug(status='duplicate')],'duplicate_of'),
               ([self.bug(status='duplicate',duplicate_of='BUG-001')],'duplicate_of')]
        for extra,expected in cases:
            self.seed(); self.records+=extra; self.save()
            errors=validator.validate(self.root)[0]
            self.assertTrue(any(expected in e for e in errors),(expected,errors))
            shutil.rmtree(self.root)
        self.seed(); self.records+=[self.bug(),self.release(links=['FEAT-001','BUG-001'])]; self.save()
        self.assertTrue(any('unfixed bug' in e for e in validator.validate(self.root)[0]))
    def test_release_rules_rejected(self):
        cases=[dict(version='1.1'),{'class':'huge'},dict(revision='HEAD')]
        for kw in cases:
            self.seed(); self.records.append(self.release(**kw)); self.save()
            self.assertTrue(validator.validate(self.root)[0],kw)
            shutil.rmtree(self.root)
        self.seed(); self.records.append(self.release()); self.records.append(self.release(id='REL-002',status='draft')); self.save()
        self.assertTrue(any('already used' in e for e in validator.validate(self.root)[0]))
        shutil.rmtree(self.root)
        self.seed(); self.records[0]['status']='verifying'; self.records.append(self.release()); self.save()
        self.assertTrue(any('unclosed feature' in e for e in validator.validate(self.root)[0]))
    def test_package_version_is_consistent(self):
        version=(BASE/'VERSION').read_text(encoding='utf-8').strip()
        versioner.parse(version)
        self.assertIn(f'Version {version} ',(BASE/'README.md').read_text(encoding='utf-8').splitlines()[1])
        changelog=(BASE/'CHANGELOG.md').read_text(encoding='utf-8')
        self.assertEqual(f'## [{version}]',next(l for l in changelog.splitlines() if l.startswith('## [')).split(' - ')[0])
        major_minor='.'.join(version.split('.')[:2])
        for guide in ('GUIDE.en.md','GUIDE.ar.md'):
            self.assertIn(major_minor,(BASE/'payload/.claude/harness'/guide).read_text(encoding='utf-8').splitlines()[1])
        self.assertEqual(version,json.loads((BASE/'package.json').read_text(encoding='utf-8'))['version'])
        self.assertEqual(version,(BASE/'payload/.claude/harness/HARNESS-VERSION').read_text(encoding='utf-8').strip())
    def checks(self,*checks):
        p=self.root/'.claude/harness/checks.json'; p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(json.dumps({'checks':list(checks)}),encoding='utf-8')
    def check_cli(self,*args,stdin=''):
        return subprocess.run([sys.executable,str(BASE/'payload/.claude/harness/tools/check.py'),'--root',str(self.root),*args],
                              input=stdin,capture_output=True,text=True,timeout=120)
    def py_check(self,name,code,**kw):
        return dict(name=name,command=[sys.executable,'-c',code],**kw)
    def test_m2_index_checks_staged_snapshot(self):
        if not shutil.which('git'):
            self.skipTest('git not installed')
        self.checks(self.py_check('staged',"from pathlib import Path; assert Path('price').read_text() == 'good'"))
        def git(*args):
            subprocess.run(['git', '-C', str(self.root), *args], check=True, capture_output=True)
        git('init', '-q')
        price = self.root/'price'
        price.write_text('bad')
        git('add', '.')
        price.write_text('good')
        self.assertEqual(2, self.check_cli('--index').returncode)
        self.assertEqual('good', price.read_text())
        git('add', 'price')
        self.assertEqual(0, self.check_cli('--index').returncode)

    def test_m2_strict_declared_exception(self):
        self.checks()
        config = self.root/'.claude/harness/checks.json'
        config.write_text(json.dumps({'checks': [], 'strict_exception': {'reason':'docs only'}}))
        self.assertEqual(1,self.check_cli('--strict').returncode)
        config.write_text(json.dumps({'checks': [], 'strict_exception': {
            'reason':'docs only','scope':'docs/','approved_by':'maintainer'}}))
        result = self.check_cli('--strict')
        self.assertEqual(0,result.returncode)
        self.assertIn('SKIPPED',result.stdout)

    def test_m2_strict_checks(self):
        self.checks(self.py_check('stop-only','pass',on=['stop']))
        self.assertIn('NOT_CONFIGURED',self.check_cli('--strict').stdout)
        self.checks(self.py_check('tests',"print('tests: 0')",test_count_pattern=r'tests: (\d+)'))
        self.assertEqual(2,self.check_cli('--strict').returncode)
        self.checks(self.py_check('tests',"print('tests: 2')",test_count_pattern=r'tests: (\d+)'))
        self.assertEqual(0,self.check_cli('--strict').returncode)

    def test_check_runs_project_checks(self):
        self.root.mkdir()
        self.assertEqual(1,self.check_cli().returncode)  # no checks.json
        self.checks(self.py_check('ok','print(1)'),self.py_check('bad','import sys; print("boom"); sys.exit(3)'))
        r=self.check_cli()
        self.assertEqual(2,r.returncode); self.assertIn('PASS ok',r.stdout); self.assertIn('FAIL bad (exit 3)',r.stdout); self.assertIn('boom',r.stdout)
        self.checks(self.py_check('slow','import time; time.sleep(5)',timeout=1))
        self.assertIn('timed out',self.check_cli().stdout)
        self.checks(dict(name='noshell',command='echo hi ; echo chained'))
        r=self.check_cli('--json')
        if shutil.which('echo'):
            self.assertEqual('hi ; echo chained',json.loads(r.stdout)[0]['tail'])  # ';' is an argument, not a second command
        self.checks(self.py_check('manual-only','import sys; sys.exit(1)',on=['manual']))
        self.assertEqual(0,self.check_cli('--on','stop').returncode)
    def test_m2_stop_failure_survives_resume(self):
        self.checks(self.py_check('bad','raise SystemExit(1)',on=['stop']))
        for n in range(3):
            self.check_cli('--hook',stdin=json.dumps({'stop_hook_active':bool(n)}))
        env = {**os.environ,'CLAUDE_PROJECT_DIR':str(self.root)}
        def resume():
            return subprocess.run([sys.executable,str(HOOKS),'session-start'],input='{}',
                                  text=True,capture_output=True,env=env,check=True).stdout
        self.assertIn('Project checks failed',resume())
        self.checks(self.py_check('ok','pass',on=['stop']))
        self.assertEqual(0,self.check_cli('--hook',stdin='{}').returncode)
        self.assertNotIn('Project checks failed',resume())

    def test_check_hook_stops_after_three_failures(self):
        self.root.mkdir()
        self.assertEqual(0,self.check_cli('--hook').returncode)  # no checks.json: does nothing
        self.checks(self.py_check('bad','import sys; sys.exit(1)',on=['stop']))
        first=self.check_cli('--hook',stdin=json.dumps({'stop_hook_active':False}))
        self.assertEqual(2,first.returncode); self.assertIn('attempt 1 of 3',first.stderr)
        self.assertEqual(2,self.check_cli('--hook',stdin=json.dumps({'stop_hook_active':True})).returncode)
        third=self.check_cli('--hook',stdin=json.dumps({'stop_hook_active':True}))
        self.assertEqual(0,third.returncode); self.assertIn('systemMessage',json.loads(third.stdout))
        again=self.check_cli('--hook',stdin=json.dumps({'stop_hook_active':False}))  # new turn starts over
        self.assertIn('attempt 1 of 3',again.stderr)
        self.checks(self.py_check('ok','print(1)',on=['stop']))
        self.assertEqual(0,self.check_cli('--hook',stdin='{}').returncode)
        self.assertEqual(0,json.loads((self.root/'.claude/harness/.state/check-state.json').read_text(encoding='utf-8'))['failures'])
    def lessons(self,*rows,columns=validator.LESSON_COLUMNS):
        p=self.root/'docs/.records/LESSONS.md'; p.parent.mkdir(parents=True,exist_ok=True)
        head='# Lessons learned\n\n| '+' | '.join(columns)+' |\n'+'|---'*len(columns)+'|\n'
        p.write_text(head+''.join(r+'\n' for r in rows),encoding='utf-8')
    def test_lessons_and_checks_validated(self):
        self.seed()
        self.lessons('| L-001 | 2026-12-10 | tests skipped | Run `npm test` after editing `src/` | src/ | check | BUG-001 |',
                     '| L-002 | 2026-12-10 | used a\\|b | Rule two | all | policy (POLICY.md) | session |')
        self.assertEqual([],validator.validate(self.root)[0])
        self.lessons('| L-001 | d | w | r | s | check | x |','| L-001 | d | w | r | s | maybe | x |','| L-3 | d | w |')
        errors=' '.join(validator.validate(self.root)[0])
        for text in ('duplicate L-001','Enforced by','row needs all'): self.assertIn(text,errors)
        self.lessons(); self.checks({'name':'x'})
        self.assertTrue(any('needs name and command' in e for e in validator.validate(self.root)[0]))
        self.checks(self.py_check('x','',on=['always']))
        self.assertTrue(any('stop and/or manual' in e for e in validator.validate(self.root)[0]))
        self.checks(); p=self.root/'.claude/harness/checks.json'
        p.write_text(json.dumps({'checks':[],'guard':{'exempt':'tests/**'}}),encoding='utf-8')
        self.assertTrue(any('guard.exempt' in e for e in validator.validate(self.root)[0]))
    def test_lessons_status_and_seen(self):
        self.seed()
        self.lessons('| L-001 | 2026-12-12 | w | r | src/** | check | BUG-001 | rule | 2 |',
                     '| L-002 | 2026-12-12 | w | r | all | none | session | hint | 1 |',columns=validator.LESSON_COLUMNS_V2)
        self.assertEqual([],validator.validate(self.root)[0])
        self.lessons('| L-001 | d | w | r | s | check | x | maybe | 0 |','| L-002 | d | w | r | s | check | x |',columns=validator.LESSON_COLUMNS_V2)
        errors=' '.join(validator.validate(self.root)[0])
        for text in ('Status must be','Seen must be','mixed table: fill Status, Seen in'): self.assertIn(text,errors)
    def test_m6_lessons_current_columns(self):
        current=validator.LESSON_COLUMNS_V3
        header=(BASE/'payload/.claude/harness/templates/lessons.md').read_text(encoding='utf-8')
        self.assertIn('| '+' | '.join(current)+' |',header)
        self.seed()
        self.lessons('| L-001 | 2026-12-12 | w | r | src/** | check | BUG-001 | rule | 2 | 2026-12-12 | pending |',columns=current)
        self.assertEqual([],validator.validate(self.root)[0])
        self.lessons('| L-001 | d | w | r | s | check | x | rule | 1 |','| L-002 | d | w | r | s | check | x | rule | 1 | soon | good |',columns=current)
        errors=' '.join(validator.validate(self.root)[0])
        for text in ('mixed table: fill Last seen, Outcome in','invalid Last seen date','outcome must be pending'): self.assertIn(text,errors)
        self.lessons(columns=current[:-1])
        self.assertIn('| Last seen | Outcome',' '.join(validator.validate(self.root)[0]))
    def test_starter_files_are_valid(self):
        installer.install(BASE/'payload',self.root,True)
        self.assertEqual([],validator.validate(self.root)[0])
        settings=json.loads((BASE/'payload/.claude/harness/settings.harness.json').read_text(encoding='utf-8'))
        self.assertTrue({'allow','ask','deny'}<=set(settings['permissions']))
        self.assertIn('Bash(git push --force *)',settings['permissions']['deny'])
        hook=settings['hooks']['Stop'][0]['hooks'][0]
        self.assertEqual('command',hook['type']); self.assertIn('--hook',hook['args'])
        hooks=settings['hooks']
        self.assertEqual(['Edit|Write|MultiEdit|NotebookEdit','Bash|PowerShell'],[e['matcher'] for e in hooks['PreToolUse']][:2])
        self.assertEqual(3,len(hooks['PreToolUse']))
        for event,word,timeout in (('PreToolUse','guard',10),('SessionStart','session-start',15),('PreCompact','precompact',15)):
            for entry in hooks[event]:
                h=entry['hooks'][0]; self.assertEqual(word,h['args'][1]); self.assertEqual(timeout,h['timeout'])
        self.assertIn('Edit(/.claude/harness/tools/**)',settings['permissions']['ask'])
        self.assertIn('Bash(git commit *--no-verify*)',settings['permissions']['deny'])
        self.assertEqual({'.claude/harness/checks.json'},installer.PROJECT_DATA)
        self.assertFalse((self.root/'docs').exists())
    def test_m6_repeat_updates_one_local_hint(self):
        self.seed()
        path = self.root/'docs/.records/LESSONS.md'
        shutil.copy(BASE/'payload/.claude/harness/templates/lessons.md',path)
        tool = BASE/'payload/.claude/harness/tools/learn.py'
        def record(source, day, *extra):
            return subprocess.run([sys.executable,'-B',str(tool),'--root',str(self.root),
                '--scope','src/**','--rule','Run contract tests','--what','Contract broke',
                '--source',source,'--date',day,*extra],capture_output=True,text=True,check=True)
        before = path.read_bytes()
        record('BUG-001','2026-12-10')
        self.assertEqual(before,path.read_bytes())
        record('BUG-001','2026-12-10','--apply')
        record('BUG-002','2026-12-12','--apply')
        record('BUG-002','2026-12-12','--apply')
        rules = [line for line in path.read_text().splitlines() if line.startswith('| L-')]
        self.assertEqual(1,len(rules))
        self.assertIn('BUG-001, BUG-002 | hint | 2 | 2026-12-12 | pending',rules[0])
        self.assertEqual([],validator.check_lessons(self.root))
        self.assertFalse((self.root/'.claude/harness/.state').exists())
        with self.assertRaises(subprocess.CalledProcessError):
            record('BUG-002','2026-12-12','--outcome','effective','--result-evidence','EVD-999','--apply')
        record('BUG-002','2026-12-12','--outcome','effective','--result-evidence','EVD-001','--apply')
        self.assertIn('effective (EVD-001)',path.read_text())

    def test_m6_evals_counts_unavailable_and_matches_conditions(self):
        self.seed()
        folder=self.root/'docs/.records/evals'
        folder.mkdir()
        def record(name,version,result,route='fast',ms=100):
            (folder/f'{name}.md').write_text(f'- harness: {version}\n- tool: claude\n- model: same\n'
                f'- scenario: Plan\n- route: {route}\n- result: {result}\n- duration_ms: {ms}\n')
        record('old','m0','pass',ms=100)
        record('new','m6','fail',ms=80)
        record('skip','m6','unavailable',ms=0)
        record('other','m6','pass',route='strict',ms=20)
        result=subprocess.run([sys.executable,'-B',str(BASE/'payload/.claude/harness/tools/evals.py'),
                               '--root',str(self.root),'--json','--compare','m0','m6'],
                              capture_output=True,text=True,check=True)
        data=json.loads(result.stdout)
        self.assertEqual(2,data['by_version_detail']['m6']['executed'])
        self.assertEqual(1,data['by_version_detail']['m6']['counts']['unavailable'])
        self.assertEqual(1,data['by_version_detail']['m6']['counts']['fail'])
        matched=data['comparison']['matched']
        self.assertEqual(1,len(matched))
        self.assertEqual(-20,matched[0]['duration_delta_ms'])
        self.assertEqual(1,len(data['comparison']['candidate_only']))

    def test_evals_summary(self):
        folder=self.root/'docs/.records/evals'; folder.mkdir(parents=True)
        for i,(v,s,r) in enumerate([('1.8.0','A','fail'),('1.9.0','A','pass'),('1.9.0','B','partial'),('1.9.0','B','pass')]):
            (folder/f'EVAL-{i}.md').write_text(f'# Eval run\n- harness: {v}\n- scenario: {s}\n- result: {r}\n',encoding='utf-8')
        (folder/'EVAL-bad.md').write_text('- harness: 1.9.0\n- result: maybe\n',encoding='utf-8')
        evals=module('evals',BASE/'payload/.claude/harness/tools/evals.py')
        runs,problems=evals.read_runs(self.root)
        self.assertEqual(4,len(runs)); self.assertEqual(1,len(problems))
        self.assertEqual({'runs':3,'rate':0.833},evals.rates(runs,'harness')['1.9.0'])
        self.assertEqual({'runs':2,'rate':0.5},evals.rates(runs,'scenario')['A'])
    def npx_cli(self,*args):
        if not shutil.which('node'): self.skipTest('node not installed')
        return subprocess.run(['node',str(BASE/'bin/harness.js'),*args],capture_output=True,text=True,stdin=subprocess.DEVNULL,timeout=120)
    def test_npx_cli_installs_project_with_yes(self):
        result=self.npx_cli('--tool','codex','--scope','project','--target',str(self.root),'--yes')
        self.assertEqual(0,result.returncode,result.stderr)
        self.assertTrue((self.root/'.agents/skills/harness-grill/SKILL.md').is_file())
        self.assertIn('AGENTS.md',result.stdout)
    def test_npx_cli_without_yes_only_previews(self):
        result=self.npx_cli('--target',str(self.root))
        self.assertEqual(0,result.returncode,result.stderr)
        self.assertIn('Rerun with --yes',result.stdout)
        self.assertFalse(self.root.exists())
    def test_npx_cli_rejects_bad_options(self):
        self.assertEqual(2,self.npx_cli('--tool','cursor').returncode)
        self.assertEqual(2,self.npx_cli('--target').returncode)
    def test_package_uses_lf(self):
        for p in BASE.rglob('*'):
            if p.is_file() and '.git' not in p.parts and '__pycache__' not in p.parts:
                self.assertNotIn(b'\r\n',p.read_bytes(),f'CRLF in {p.relative_to(BASE)}')

HOOKS=BASE/'payload/.claude/harness/tools/hooks.py'
hooks=module('hooks',HOOKS)

class HookTests(unittest.TestCase):
    """.claude/harness/tools/hooks.py and validate.py --audit."""
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()/'proj'; self.root.mkdir()
    def env(self,**extra):
        env={k:v for k,v in os.environ.items() if k not in ('PYTHONIOENCODING','HARNESS_HOOKS','HARNESS_TRACE','CLAUDE_PROJECT_DIR')}
        env['CLAUDE_PROJECT_DIR']=str(self.root); env.update(extra); return env
    def run_hook(self,command,event,**env):
        return subprocess.run([sys.executable,str(HOOKS),command],input=json.dumps(event,ensure_ascii=False).encode('utf-8'),
                              capture_output=True,env=self.env(**env),timeout=60)
    def edit(self,path,sid='s1',tool='Edit',**env):
        return self.run_hook('guard',{'session_id':sid,'tool_name':tool,'tool_input':{'file_path':str(self.root/path)}},**env)
    def bash(self,command,sid='s1',**env):
        return self.run_hook('guard',{'session_id':sid,'tool_name':'Bash','tool_input':{'command':command}},**env)
    def write(self,path,text='x = 1\n'):
        p=self.root/path; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(text,encoding='utf-8')
    def git_init(self,where=None):
        if not shutil.which('git'): self.skipTest('git not installed')
        subprocess.run(['git','init','-q',str(where or self.root)],check=True)
    def err(self,result): return result.stderr.decode('utf-8')

    def lean(self,tool,data,sid='s1',**extra):
        return self.run_hook('guard',{'session_id':sid,'tool_name':f'mcp__lean-ctx__{tool}','tool_input':data,**extra})
    def test_lean_ctx_shell_tools_are_guarded(self):
        bad='git commit --no-verify -m x'
        for tool,data in (('ctx_shell',{'command':bad}),('shell',{'command':bad}),
                          ('ctx_execute',{'language':'shell','code':'cd src\n'+bad}),
                          ('ctx_call',{'name':'ctx_shell','arguments':{'command':bad}}),
                          ('ctx_call',{'name':'ctx_shell','arguments':json.dumps({'command':bad})})):
            self.assertEqual(2,self.lean(tool,data).returncode,(tool,data))
        for tool,data in (('ctx_shell',{'command':'git commit -m x'}),('ctx_shell',{}),('ctx_shell',{'background_action':'status'}),
                          ('ctx_call',{'name':'ctx_tree'}),('ctx_call',{'name':'ctx_shell','arguments':'{'}),('ctx_read',{'path':'src/a.py'})):
            r=self.lean(tool,data); self.assertEqual((0,b''),(r.returncode,r.stderr),(tool,data))
        self.assertEqual(2,self.run_hook('guard',{'tool_name':'mcp__plugin_x_lean-ctx__ctx_shell','tool_input':{'command':bad}}).returncode)
    def test_lean_ctx_edits_are_gated(self):
        for tool,data in (('ctx_patch',{'path':'src/a.py','op':'set_line'}),('ctx_edit',{'path':str(self.root/'src/a.py')}),
                          ('ctx_refactor',{'action':'rename','path':'src/a.py'}),
                          ('ctx_call',{'name':'ctx_patch','arguments':{'path':'src/a.py'}})):
            sid=tool+str(len(data)); first=self.lean(tool,data,sid)
            self.assertEqual(2,first.returncode,tool); self.assertIn('src/a.py',self.err(first))
            self.assertEqual(0,self.lean(tool,data,sid).returncode,tool)
            self.assertEqual(0,self.edit('src/a.py',sid).returncode)  # one memory for both tool families
        self.assertEqual(0,self.lean('ctx_refactor',{'action':'references','path':'src/z.py'}).returncode)
        self.assertEqual(0,self.lean('ctx_patch',{'path':'README.md'}).returncode)
        # An ack sent through ctx_shell counts for ctx_patch.
        self.assertEqual(0,self.lean('ctx_shell',{'command':'python .claude/harness/tools/hooks.py ack src/k.py'},'ack').returncode)
        self.assertEqual(0,self.lean('ctx_patch',{'path':'src/k.py'},'ack').returncode)
    def test_lean_ctx_batch_is_one_block(self):
        names=[f'src/f{i:02}.py' for i in range(20)]
        batch={'ops':[{'op':'set_line','path':n} for n in names]}
        first=self.lean('ctx_patch',batch); message=self.err(first)
        self.assertEqual(2,first.returncode)
        for name in names: self.assertIn(name,message)
        self.assertEqual(0,self.lean('ctx_patch',batch).returncode)
        self.assertEqual(2,self.lean('ctx_patch',{'ops':[{'path':names[0]},{'path':'src/new.py'}]}).returncode)
    def test_lean_ctx_protected_files_and_planning(self):
        r=self.lean('ctx_patch',{'path':'.claude/harness/checks.json'}); out=json.loads(r.stdout)['hookSpecificOutput']
        self.assertEqual((0,'ask','PreToolUse'),(r.returncode,out['permissionDecision'],out['hookEventName']))
        mixed={'ops':[{'path':'.claude/harness/tools/hooks.py'},{'path':'src/a.py'}]}
        blocked=self.lean('ctx_patch',mixed)
        self.assertEqual((2,b''),(blocked.returncode,blocked.stdout))
        self.assertIn('"ask"',self.lean('ctx_patch',mixed).stdout.decode())
        self.assertEqual(b'',self.edit('.claude/harness/checks.json').stdout)  # native tools keep the ask rules
        plan={'permission_mode':'plan'}; outside=str(self.root.parent/'plan.md')
        self.assertEqual(2,self.lean('ctx_patch',{'path':'README.md'},**plan).returncode)
        self.assertEqual(0,self.lean('ctx_patch',{'path':outside},**plan).returncode)
        self.assertEqual(2,self.lean('ctx_patch',{'ops':[{'path':outside},{'path':'README.md'}]},**plan).returncode)
    def test_lean_ctx_matcher_and_audit(self):
        harness=json.loads((BASE/'payload/.claude/harness/settings.harness.json').read_text(encoding='utf-8'))
        matcher=harness['hooks']['PreToolUse'][2]['matcher']
        for tool in ('ctx_patch','ctx_edit','ctx_refactor','ctx_shell','shell','ctx_execute','ctx_call'):
            self.assertRegex(f'mcp__lean-ctx__{tool}',f'^{matcher}$')
        self.assertNotRegex('mcp__lean-ctx__ctx_read',f'^{matcher}$')
        self.settings('settings.json',harness)
        self.assertNotIn('lean-ctx tools',self.audit().stdout)  # not used here, so not mentioned
        self.write('.mcp.json','{"mcpServers":{"lean-ctx":{}}}')
        self.assertIn('OK   PreToolUse hook covers the lean-ctx tools',self.audit().stdout)
        harness['hooks']['PreToolUse'].pop(); self.settings('settings.json',harness)
        self.assertIn('MISS PreToolUse hook covers the lean-ctx tools',self.audit().stdout)
    def test_gate_blocks_once_per_file_set(self):
        self.git_init()
        for name in ('src/a.py','src/b.py','src/c.py'): self.write(name)
        first=self.edit('src/a.py')
        self.assertEqual(2,first.returncode)
        message=self.err(first)
        for name in ('src/a.py','src/b.py','src/c.py'): self.assertIn(name,message)
        self.assertIn('hooks.py ack',message)
        self.assertLessEqual(len(message.splitlines()),8+3)
        self.assertEqual(0,self.edit('src/b.py').returncode)  # any file of the pending set is the retry
        self.assertEqual(0,self.edit('src/a.py').returncode)
        self.assertEqual(0,self.edit('src/c.py').returncode)
        self.write('src/d.py')
        second=self.edit('src/d.py')
        self.assertEqual(2,second.returncode)
        self.assertNotIn('src/a.py',self.err(second)); self.assertNotIn('hooks.py ack',self.err(second))
        self.assertEqual(2,self.edit('src/a.py',sid='s2').returncode)  # another session starts again
    def test_gate_pending_set_replaced_by_unrelated_edit(self):
        self.git_init(); self.write('src/a.py'); self.write('src/b.py')
        self.assertEqual(2,self.edit('src/a.py').returncode)
        self.write('lib/z.py')
        z=self.edit('lib/z.py'); self.assertEqual(2,z.returncode)
        self.assertIn('lib/z.py',self.err(z))
        self.assertEqual(0,self.edit('src/b.py').returncode)  # b was listed again in z's set
    def test_gate_skips_and_keys(self):
        self.write('tests/helpers.py'); self.write('src/tests/x.py')
        for path in ('README.md','docs/.records/x.py','tests/helpers.py','src/tests/x.py','src/a.test.ts','dist/app.js'):
            self.assertEqual(0,self.edit(path).returncode,path)
        outside=self.run_hook('guard',{'session_id':'s1','tool_name':'Edit','tool_input':{'file_path':str(Path(self.temp.name)/'other.py')}})
        self.assertEqual(0,outside.returncode)
        self.assertEqual(2,self.edit('db/migrations/001.sql').returncode)  # migrations stay gated
        self.assertEqual(0,self.edit('db/migrations/001.sql').returncode)
        if os.name=='nt':
            self.assertEqual(hooks.file_key(self.root,str(self.root/'Src/A.py')),hooks.file_key(self.root,str(self.root).lower()+'/src/a.py'))
        self.assertEqual('src/a.py',hooks.file_key(self.root,'src/a.py'))
        self.assertIsNone(hooks.file_key(self.root,'../x.py'))
    def test_gate_without_git_and_payload_variants(self):
        self.write('src/b.py')
        r=self.edit('src/a.py',tool='Write'); self.assertEqual(2,r.returncode)
        self.assertIn('who will call it',self.err(r)); self.assertNotIn('src/b.py',self.err(r))  # no git: the target only
        r=self.edit('src/b.py',tool='Write'); self.assertIn('who imports or uses it',self.err(r))
        nb=self.run_hook('guard',{'session_id':'s1','tool_name':'NotebookEdit','tool_input':{'notebook_path':str(self.root/'n.ipynb')}})
        self.assertEqual(2,nb.returncode)
        sub=self.run_hook('guard',{'tool_name':'MultiEdit','agent_id':'x','tool_input':{'file_path':str(self.root/'m.py')}})
        self.assertEqual(2,sub.returncode); self.assertIn('your delegated brief',self.err(sub))
        state=json.loads((self.root/'.claude/harness/.state/guard-state.json').read_text(encoding='utf-8'))
        self.assertIn('_nosession',state['sessions'])
    def test_gate_profiles_and_failure_handling(self):
        self.assertEqual(0,self.edit('a.py',HARNESS_HOOKS='off').returncode)
        self.assertEqual(0,self.bash('git commit --no-verify',HARNESS_HOOKS='off').returncode)
        (self.root/'.claude/harness').mkdir(parents=True)
        (self.root/'.claude/harness/checks.json').write_text(json.dumps({'checks':[],'guard':{'exempt':['**']}}),encoding='utf-8')
        self.assertEqual(0,self.edit('src/deep/a.py').returncode)
        self.assertEqual(2,self.bash('git commit --no-verify').returncode)
        (self.root/'.claude/harness/checks.json').unlink()
        (self.root/'.claude/harness/.state').mkdir(parents=True,exist_ok=True); (self.root/'.claude/harness/.state/guard-state.json').write_text('{not json',encoding='utf-8')
        self.assertEqual(2,self.edit('a.py').returncode)  # a corrupt state starts fresh, no crash
        (self.root/'.claude/harness/.state/guard-state.lock').write_text('',encoding='utf-8')  # held by another process
        self.assertEqual(0,self.edit('b.py').returncode)  # cannot record: fail open
        (self.root/'.claude/harness/.state/guard-state.lock').unlink()
        broken=self.run_hook('guard',{'tool_name':'Edit','tool_input':[1]})
        self.assertEqual(0,broken.returncode); self.assertIn('unexpected error',self.err(broken))
    def test_git_bypass_detection(self):
        def blocked(command): return any(hooks.git_bypass(w) for w in hooks.segments(command,True))
        for command in ('git commit -am x -n','git -C . commit --no-verify','git commit --no-veri',
                        'git -c core.hooksPath=/dev/null commit','a && git push --no-verify',
                        'git commit -m "a; b" --no-verify','git commit -u -n','x\ngit commit -n'):
            self.assertTrue(blocked(command),command)
        for command in ('git config --get core.hooksPath','git commit -m "-n"','git commit -mn','git commit -uno',
                        'git commit -m "a; b"','git push -n','git commit --no-verbose','echo git commit --no-verify'):
            self.assertFalse(blocked(command),command)
        self.assertEqual(2,self.bash('git -c core.hooksPath=x commit -m y').returncode)
        r=self.bash('git commit -m "unbalanced'); self.assertEqual(0,r.returncode); self.assertIn('not checked',self.err(r))
    def test_ack_records_files_for_the_session(self):
        self.write('src/a.py'); (self.root/'pkg').mkdir()
        self.assertEqual(0,self.bash('python .claude/harness/tools/hooks.py ack src/a.py src\\b.py').returncode)
        self.assertEqual(0,self.edit('src/a.py').returncode)
        self.assertEqual(0,self.edit('src/b.py').returncode)
        self.assertEqual(2,self.edit('src/a.py',sid='s2').returncode)
        self.bash('py .claude/harness/tools/hooks.py ack pkg "src/*.py" ../out.py src/c.py')
        self.assertEqual(0,self.edit('src/c.py').returncode)
        self.assertEqual(2,self.edit('pkg/x.py').returncode)
        cli=subprocess.run([sys.executable,str(HOOKS),'ack','pkg','src/*.py','../out.py','src/d.py'],capture_output=True,
                           text=True,encoding='utf-8',env=self.env(),cwd=self.root,timeout=60)
        self.assertEqual(1,cli.returncode)
        for text in ('acknowledged: src/d.py','a folder','glob characters','outside the project'): self.assertIn(text,cli.stdout)
        self.assertEqual(['x.py','src\\b.py'],hooks.ack_args('py .claude\\harness\\tools\\hooks.py ack x.py "src\\b.py"'))
        self.assertEqual(['x.py'],hooks.ack_args('python3 ./.claude/harness/tools/hooks.py ack x.py'))
        self.assertEqual([],hooks.ack_args('echo "python .claude/harness/tools/hooks.py ack x.py"'))
    def test_concurrent_acks_both_survive(self):
        event=lambda f,s: json.dumps({'session_id':s,'tool_name':'Bash','tool_input':{'command':f'python .claude/harness/tools/hooks.py ack {f}'}})
        procs=[subprocess.Popen([sys.executable,str(HOOKS),'guard'],stdin=subprocess.PIPE,env=self.env()) for _ in range(2)]
        for proc,f in zip(procs,('one.py','two.py')):  # feed both before waiting, so they race for the lock
            proc.stdin.write(event(f,'s1').encode()); proc.stdin.close()
        for proc in procs: self.assertEqual(0,proc.wait(timeout=60))
        keys=json.loads((self.root/'.claude/harness/.state/guard-state.json').read_text(encoding='utf-8'))['sessions']['s1']['keys']
        self.assertEqual(['one.py','two.py'],sorted(keys))
    def test_git_paths_for_subfolder_project_and_large_sets(self):
        repo=self.root; self.root=repo/'app'; self.root.mkdir()
        self.git_init(repo)
        (repo/'other.py').write_text('x',encoding='utf-8')
        self.write('src/b.py'); self.write('src/ملف.py')
        r=self.edit('src/a.py'); message=self.err(r)
        self.assertIn('src/b.py',message); self.assertIn('src/ملف.py',message); self.assertNotIn('- other.py',message)
        for i in range(20): self.write(f'many/f{i:02}.py')
        big=self.edit('lib/new.py',sid='s9'); listed=[l[2:] for l in self.err(big).splitlines() if l.startswith('- ')]
        self.assertEqual(15,len(listed))
        self.assertEqual(0,self.edit(listed[-1],sid='s9').returncode)
        unlisted=next(k for k in hooks.changed_files(self.root) if k not in listed and k.endswith('.py'))
        self.assertEqual(2,self.edit(unlisted,sid='s9').returncode)
    def registry(self,*records):
        p=self.root/'docs/.records/registry.json'; p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(json.dumps({'schema_version':1,'artifacts':list(records)}),encoding='utf-8')
    def test_m6_hooks_load_heavy_modules_only_when_needed(self):
        code='import sys; before=set(sys.modules); import hooks; print(sorted({"subprocess","tempfile","hashlib"}&(set(sys.modules)-before)))'
        out=subprocess.run([sys.executable,'-B','-S','-c',code],cwd=HOOKS.parent,capture_output=True,text=True,check=True)
        self.assertEqual('[]',out.stdout.strip())
    def test_m6_compact_refreshes_sources_and_selects_current_evidence(self):
        self.write('docs/session.md','## Next exact action\nold next action')
        self.write('docs/adr.md','## Decision\nold approach')
        self.write('docs/evidence.md','passes')
        self.write('docs/.records/PROJECT-MAP.md','old map')
        self.write('price.py','old code')
        records = [
            dict(id='SES-001',kind='session',path='docs/session.md',session_id='s1',
                 workspace=str(self.root),task='TASK-001',links=['ADR-001']),
            dict(id='ADR-001',kind='adr',status='accepted',path='docs/adr.md'),
            dict(id='TASK-001',kind='task',path='docs/task.md',links=['EVD-001','EVD-002']),
            dict(id='EVD-001',kind='evidence',result='pass',path='docs/evidence.md',
                 revision='sha256:'+'0'*64,links=['TASK-001']),
            dict(id='EVD-002',kind='evidence',result='pass',path='docs/evidence.md',
                 revision='sha256:'+'1'*64,links=['TASK-001']),
        ]
        self.registry(*records)
        self.assertEqual(0,self.run_hook('precompact',{'session_id':'s1'},HARNESS_FOCUSED_CONTEXT='1').returncode)
        self.assertEqual(0,self.run_hook('precompact',{'session_id':'other'},HARNESS_FOCUSED_CONTEXT='1').returncode)
        self.write('docs/session.md','## Next exact action\nverify new behavior\n## Constraints\nread only')
        self.write('docs/adr.md','## Decision\nuse the new approach')
        self.write('docs/.records/PROJECT-MAP.md','updated map')
        self.write('price.py','new code')
        records[-1]['revision'] = validator.snapshot(self.root)
        self.registry(*records)
        result = self.run_hook('session-start',{'session_id':'s1','source':'compact'},HARNESS_FOCUSED_CONTEXT='1')
        context = json.loads(result.stdout)['hookSpecificOutput']['additionalContext']
        self.assertIn('verify new behavior',context)
        self.assertIn('Sources changed since compaction',context)
        self.assertIn('use the new approach',context)
        self.assertIn('EVD-002',context)
        self.assertNotIn('EVD-001',context)
        self.assertNotIn('old approach',context)
        resumed = self.run_hook('session-start',{'session_id':'s1','source':'resume'},HARNESS_FOCUSED_CONTEXT='1')
        self.assertIn(b'Sources changed since compaction',resumed.stdout)

    def test_session_start_and_precompact(self):
        empty=self.run_hook('session-start',{'session_id':'s1','source':'startup'})
        context=json.loads(empty.stdout.decode('utf-8'))['hookSpecificOutput']['additionalContext']
        self.assertIn('no session record',context)
        for ident,action in (('SES-001','old step'),('SES-002','شغّل الاختبارات بعد تعديل src')):
            self.write(f'docs/{ident}.md',f'# Session\n\n## Next exact action and required context\n{action}\n')
        self.registry(*[dict(id=i,kind='session',path=f'docs/{i}.md',status='recorded',owner='t',updated='2026-12-12',links=[])
                        for i in ('SES-001','SES-002')])
        self.write('docs/.records/runs/DOC-001/run.md','# Run\n## Resume\nreview stage next\n')
        (self.root/'.claude/harness/.state').mkdir(parents=True,exist_ok=True); (self.root/'.claude/harness/.state/check-state.json').write_text('{"failures": 2}',encoding='utf-8')
        out=self.run_hook('session-start',{'session_id':'s1','source':'startup'})
        self.assertEqual(0,out.returncode)
        context=json.loads(out.stdout.decode('utf-8'))['hookSpecificOutput']['additionalContext']
        self.assertIn('SES-002',context); self.assertIn('شغّل الاختبارات',context); self.assertNotIn('old step',context)
        self.assertIn('DOC-001',context); self.assertIn('2 attempt',context); self.assertLessEqual(len(context),2000)
        self.assertEqual(0,self.run_hook('precompact',{'session_id':'s1'}).returncode)
        same=self.run_hook('session-start',{'session_id':'s1','source':'compact'}).stdout.decode('utf-8')
        other=self.run_hook('session-start',{'session_id':'s2','source':'compact'}).stdout.decode('utf-8')
        self.assertIn('Before compaction',same); self.assertNotIn('Before compaction',other)
    def test_session_start_lessons_by_scope(self):
        self.git_init(); self.write('src/x.py')
        head=(BASE/'payload/.claude/harness/templates/lessons.md').read_text(encoding='utf-8')
        self.write('docs/.records/LESSONS.md',head+'| L-001 | d | w | Run tests after src edits | src/** | check | B | rule | 1 |\n'
                   '| L-002 | d | w | Hint only | src/** | none | B | hint | 1 |\n'
                   '| L-003 | d | w | Not matched | lib/** | none | B | rule | 1 |\n'
                   '| L-004 | d | w | Old rule | src/** | none | B | superseded | 1 |\n')
        context=json.loads(self.run_hook('session-start',{'session_id':'s1'}).stdout.decode('utf-8'))['hookSpecificOutput']['additionalContext']
        self.assertIn('L-001',context)
        for ident in ('L-002','L-003','L-004'): self.assertNotIn(ident,context)
        self.assertTrue(hooks.glob_match('src/**','src/deep/x.py'))
    def audit(self,*args):
        home=Path(self.temp.name)/'home'; home.mkdir(exist_ok=True)
        return subprocess.run([sys.executable,str(BASE/'payload/.claude/harness/tools/validate.py'),'--root',str(self.root),'--audit',
                               '--home',str(home),*args],capture_output=True,text=True,encoding='utf-8',timeout=60)
    def settings(self,name,data):
        p=self.root/'.claude'/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(data),encoding='utf-8')
    def test_audit(self):
        r=self.audit()
        self.assertEqual(0,r.returncode); self.assertIn('MISS PreToolUse hook',r.stdout); self.assertIn('Top actions',r.stdout)
        harness=json.loads((BASE/'payload/.claude/harness/settings.harness.json').read_text(encoding='utf-8'))
        harness['hooks']['PostToolUse']=[{'hooks':[{'type':'command','command':'lint-runner'}]}]
        self.settings('settings.json',harness)
        self.write('.claude/harness/checks.json',json.dumps({'checks':[{'name':'t','command':'x'}]}))
        self.registry(dict(id='SES-001',kind='session',path='x.md',status='recorded',owner='t',updated='2026-12-12',links=[]))
        self.write('.claude/rules/harness.md','See .claude/harness/POLICY.md\n')
        r=self.audit('--json'); report=json.loads(r.stdout)
        self.assertEqual(0,r.returncode); self.assertTrue(all(p['ok'] for p in report['presence']),report['presence'])
        self.assertIn('lint-runner',' '.join(report['other_hooks']))
        secret='sk-ant-'+'A1b2C3d4'*4
        self.write('CLAUDE.md',f'key: {secret}\n')
        self.settings('settings.local.json',{'env':{'HARNESS_HOOKS':'off','TOKEN':'ghp_'+'x'*36},'permissions':{'allow':['Bash(*)']}})
        r=self.audit()
        self.assertEqual(1,r.returncode)
        self.assertIn('CLAUDE.md:1',r.stdout); self.assertIn('settings.local.json:1',r.stdout); self.assertIn('Bash(*)',r.stdout)
        self.assertNotIn('A1b2C3d4',r.stdout+r.stderr); self.assertNotIn('xxxxxxxx',r.stdout+r.stderr)
        self.assertNotIn('committed',r.stdout)  # off in settings.local.json is fine
        harness['env']={'HARNESS_HOOKS':'off'}; harness['permissions']['defaultMode']='bypassPermissions'
        self.settings('settings.json',harness)
        r=self.audit(); self.assertIn('committed',r.stdout); self.assertIn('bypassPermissions',r.stdout)
    # Antigravity: camelCase payloads, JSON decisions on stdout, always exit 0.
    def agy(self,command,tool=None,args=None,conv='c1',root_conv=None,**extra):
        event={'conversationId':conv,'workspacePaths':[str(self.root)],'cwd':str(self.root),
               'hookEventName':'PreToolUse' if tool else 'SessionStart',**extra}
        if root_conv: event['rootConversationId']=root_conv
        if tool: event['toolCall']={'id':'t1','name':tool,'args':args or {}}
        env={k:v for k,v in os.environ.items() if k not in ('PYTHONIOENCODING','HARNESS_HOOKS','CLAUDE_PROJECT_DIR')}
        r=subprocess.run([sys.executable,str(HOOKS),command],input=json.dumps(event,ensure_ascii=False).encode('utf-8'),
                         capture_output=True,env=env,timeout=60,cwd=str(self.root))
        out=r.stdout.decode('utf-8').strip()
        return r.returncode,(json.loads(out) if out else None)
    def test_antigravity_gate(self):
        self.write('src/a.py')
        code,out=self.agy('guard','edit_file',{'Path':str(self.root/'src/a.py')})
        self.assertEqual(0,code); self.assertEqual('deny',out['decision']); self.assertIn('src/a.py',out['reason'])
        self.assertEqual((0,None),self.agy('guard','edit_file',{'Path':str(self.root/'src/a.py')}))  # the retry
        code,out=self.agy('guard','write_file',{'Path':str(self.root/'src/new.py'),'Content':'x'})
        self.assertEqual('deny',out['decision']); self.assertIn('who will call it',out['reason'])
        code,out=self.agy('guard','edit_file',{'Path':str(self.root/'src/b.py')},conv='sub',root_conv='c1')
        self.assertEqual('deny',out['decision']); self.assertIn('your delegated brief',out['reason'])
        self.assertNotIn("the user's instruction",out['reason'])
        code,out=self.agy('guard','edit_file',{'Path':str(self.root/'.eslintrc.json')})
        self.assertEqual('force_ask',out['decision'])
        self.assertEqual((0,None),self.agy('guard','edit_file',{'Path':str(self.root/'README.md')}))
    def test_antigravity_shell(self):
        code,out=self.agy('guard','run_command',{'CommandLine':'git commit -m x --no-verify'})
        self.assertEqual(0,code); self.assertEqual('deny',out['decision']); self.assertIn('hook',out['reason'])
        self.write('src/c.py')
        code,out=self.agy('guard','run_command',{'CommandLine':'python .claude/harness/tools/hooks.py ack src/c.py'})
        self.assertEqual('auto_approve',out['decision'])
        self.assertEqual((0,None),self.agy('guard','edit_file',{'Path':str(self.root/'src/c.py')}))
        self.assertEqual((0,None),self.agy('guard','run_command',{'CommandLine':'git status'}))
    def test_antigravity_session_start_and_errors(self):
        self.registry(dict(id='SES-001',kind='session',path='docs/s.md',status='recorded',owner='t',updated='2026-12-12',links=[]))
        self.write('docs/s.md','# جلسة\n\n## Next exact action\nراجع الخطة\n')
        code,out=self.agy('session-start')
        self.assertEqual(0,code)
        text=out['injectSteps'][0]['systemMessage']['systemMessage']
        self.assertIn('SES-001',text)
        r=subprocess.run([sys.executable,str(HOOKS),'guard'],input=b'{"toolCall": "broken", "conversationId": 1}',
                         capture_output=True,timeout=60,cwd=str(self.root))
        self.assertEqual(0,r.returncode); self.assertEqual(b'',r.stdout.strip())
    def test_antigravity_stop_hook(self):
        check=BASE/'payload/.claude/harness/tools/check.py'
        p=self.root/'.claude/harness/checks.json'; p.parent.mkdir(parents=True)
        p.write_text(json.dumps({'checks':[{'name':'bad','command':[sys.executable,'-c','raise SystemExit(1)']}]}),encoding='utf-8')
        def stop(**extra):
            event={'conversationId':'c1','hookEventName':'Stop','workspacePaths':[str(self.root)],'cwd':str(self.root),
                   'terminationReason':'NO_TOOL_CALL','fullyIdle':True,**extra}
            env={k:v for k,v in os.environ.items() if k!='CLAUDE_PROJECT_DIR'}
            r=subprocess.run([sys.executable,str(check),'--hook'],input=json.dumps(event).encode(),capture_output=True,
                             env=env,timeout=120,cwd=str(Path(self.temp.name)))
            out=r.stdout.decode('utf-8').strip()
            return r.returncode,(json.loads(out) if out else None)
        self.assertEqual((0,None),stop(terminationReason='USER_CANCELED'))
        code,out=stop(); self.assertEqual(0,code); self.assertEqual('continue',out['decision']); self.assertIn('attempt 1',out['reason'])
        code,out=stop(continuationActive=True); self.assertIn('attempt 2',out['reason'])
        code,out=stop(continuationActive=True); self.assertEqual('stop',out['decision'])
    def stop_hook(self,**env):
        return subprocess.run([sys.executable,str(BASE/'payload/.claude/harness/tools/check.py'),'--hook'],input=b'{}',
                              capture_output=True,env=self.env(**env),timeout=60).returncode
    def test_stop_hook_sees_every_change(self):
        self.git_init()
        def git(*args):
            subprocess.run(['git','-C',str(self.root),'-c','user.name=t','-c','user.email=t@example.com',*args],check=True,capture_output=True)
        # The check fails when any code file contains BAD, and counts its runs in the ignored state folder.
        self.write('.gitignore','.state/\n')
        self.write('.claude/harness/checks.json',json.dumps({'checks':[{'name':'c','command':[sys.executable,'check_me.py']}]}))
        self.write('check_me.py',"import pathlib,sys\nopen('.claude/harness/.state/runs','a').write('x')\n"
                   "sys.exit(any('BAD' in p.read_text(encoding='utf-8') for p in pathlib.Path('src').rglob('*.py')))\n")
        runs=lambda: len((self.root/'.claude/harness/.state/runs').read_text())
        self.write('src/a.py','ok\n'); self.write('.claude/harness/.state/x','')
        git('add','-A')
        self.assertEqual(0,self.stop_hook())
        self.write('src/a.py','BAD\n'); git('add','-A')
        self.assertEqual(2,self.stop_hook())  # staged before the first commit
        self.write('src/a.py','ok\n'); git('add','-A'); git('commit','-qm','one')
        self.write('src/ملف.py','ok\n')
        self.assertEqual(0,self.stop_hook()); count=runs()
        self.assertEqual(0,self.stop_hook()); self.assertEqual(count,runs())  # nothing changed: skipped
        self.write('src/ملف.py','BAD\n')
        self.assertEqual(2,self.stop_hook())  # an untracked file changed after the pass
        self.write('src/ملف.py','ok\n'); git('add','-A'); git('commit','-qm','two')
        self.assertEqual(0,self.stop_hook())
        self.write('src/a.py','BAD\n'); git('commit','-qam','three')
        self.assertEqual(2,self.stop_hook())  # broken in a commit, so the tree is clean again
    def test_off_switch_stops_the_stop_hook(self):
        self.write('.claude/harness/checks.json',json.dumps({'checks':[{'name':'bad','command':[sys.executable,'-c','raise SystemExit(1)']}]}))
        self.assertEqual(2,self.stop_hook())
        self.assertEqual(0,self.stop_hook(HARNESS_HOOKS='off'))
        r=subprocess.run([sys.executable,str(BASE/'payload/.claude/harness/tools/check.py'),'--on','stop'],capture_output=True,
                         env=self.env(HARNESS_HOOKS='off'),timeout=60)
        self.assertEqual(2,r.returncode)  # pre-commit and CI still check
    def test_audit_antigravity(self):
        (self.root/'.agents').mkdir()
        hooks_json=json.loads((BASE/'payload/.claude/harness/hooks.antigravity.json').read_text(encoding='utf-8'))
        hooks_json['other-linter']={'PostToolUse':[{'matcher':'edit_file','hooks':[{'type':'command','command':'lint-runner x'}]}]}
        (self.root/'.agents/hooks.json').write_text(json.dumps(hooks_json),encoding='utf-8')
        self.write('.agents/skills/harness-workflow/SKILL.md','x')
        self.write('AGENTS.md','Read .claude/harness/POLICY.md first.\n')
        self.write('.claude/harness/checks.json',json.dumps({'checks':[{'name':'t','command':'x'}]}))
        self.registry(dict(id='SES-001',kind='session',path='x.md',status='recorded',owner='t',updated='2026-12-12',links=[]))
        r=self.audit('--json'); report=json.loads(r.stdout)
        self.assertEqual(0,r.returncode,r.stderr); self.assertEqual('antigravity',report['tool'])
        self.assertTrue(all(p['ok'] for p in report['presence']),report['presence'])
        self.assertIn('lint-runner',' '.join(report['other_hooks']))
        hooks_json['harness-guard']['enabled']=False
        (self.root/'.agents/hooks.json').write_text(json.dumps(hooks_json),encoding='utf-8')
        secret='ghp_'+'Q'*36
        self.write('AGENTS.md',f'Read .claude/harness/POLICY.md first.\ntoken: {secret}\n')
        r=self.audit()
        self.assertEqual(1,r.returncode); self.assertIn('MISS PreToolUse hook',r.stdout); self.assertIn('AGENTS.md:2',r.stdout)
        self.assertNotIn('QQQQQQQQ',r.stdout+r.stderr)
    def test_pre_commit_template(self):
        self.git_init()
        shutil.copytree(BASE/'payload/.claude/harness/tools',self.root/'.claude/harness/tools',ignore=shutil.ignore_patterns('__pycache__'))
        hook=self.root/'.git/hooks/pre-commit'; hook.parent.mkdir(exist_ok=True)
        shutil.copy(BASE/'payload/.claude/harness/templates/pre-commit',hook); hook.chmod(0o755)
        self.write('check_me.py',"import os,sys,subprocess,tempfile\n"
                   "d=tempfile.mkdtemp(); subprocess.run(['git','init','-q',d],check=True)\n"
                   "top=subprocess.run(['git','-C',d,'rev-parse','--absolute-git-dir'],capture_output=True,text=True).stdout\n"
                   "sys.exit(os.path.exists('BAD') or os.path.basename(d) not in top)\n")
        self.write('.claude/harness/checks.json',json.dumps({'checks':[{'name':'own','command':[sys.executable,'check_me.py']}]}))
        def commit():
            subprocess.run(['git','-C',str(self.root),'add','-A'],check=True,capture_output=True)
            return subprocess.run(['git','-C',str(self.root),'-c','user.name=t','-c','user.email=t@example.com','commit','-m','x'],
                                  capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=120)
        self.write('BAD'); r=commit()
        self.assertNotEqual(0,r.returncode); self.assertIn('FAIL own',r.stdout+r.stderr)
        (self.root/'BAD').unlink(); r=commit()
        self.assertEqual(0,r.returncode,r.stdout+r.stderr)
    def skill_text(self, name):
        return (BASE/'payload/.claude/skills'/('harness-'+name)/'SKILL.md').read_text(encoding='utf-8')

    def test_m1_draft_policy(self):
        for name in ('workflow','plan','start','understand','sync','bug'):
            with self.subTest(skill=name):
                text = self.skill_text(name)
                self.assertTrue('draft-only' in text[:1200], name)
        workflow = self.skill_text('workflow')
        self.assertLess(workflow.index('After save authorization'), workflow.index('Create or reopen'))
        self.assertNotIn('then retry.', workflow)
        self.assertIn('stop after a denial', workflow)

    def test_m1_denial_preserves_stop_condition(self):
        denied = self.edit('price.py')
        self.assertEqual(2, denied.returncode)
        self.assertIn('do not retry', self.err(denied).lower())
        self.assertNotIn('Then retry the edit.', self.err(denied))

    def test_m1_memory_briefs(self):
        agents = BASE/'payload/.claude/agents'
        for text in [self.skill_text('workflow'),self.skill_text('refine'),self.skill_text('plan'),
                     *((agents/f'harness-{role}.md').read_text(encoding='utf-8') for role in ('planner','critic'))]:
            with self.subTest(document=text.splitlines()[1]):
                self.assertTrue(all(key in text for key in ('input_id','content:', 'path:', 'result_file: none')))
                self.assertNotIn('in the plan file', text)
                self.assertNotIn('if writing is refused', text)

    def test_m1_round_budget(self):
        policy = (BASE/'payload/.claude/harness/WORKFLOW.md').read_text(encoding='utf-8')
        self.assertIn('including critic B',policy)
        for name in ('workflow','plan','refine'):
            self.assertIn('clear `chore`',self.skill_text(name))
        refine = self.skill_text('refine')
        self.assertLess(refine.index('round limit reached'),refine.index('`converged` (no critical'))
        self.assertIn('confirmation pending',refine)

    def test_m1_direct_planning_scope(self):
        for name in ('plan','refine','workflow'):
            with self.subTest(skill=name):
                self.assertIn('behavior changes are never chores', self.skill_text(name).lower())
        grill = self.skill_text('grill')
        self.assertTrue('draft-only' in grill and 'save authorization' in grill)

    def test_m3_doctor_conflicting_skill_scopes(self):
        self.write('.claude/skills/harness-plan/SKILL.md')
        home = self.root/'test-home'
        self.write('test-home/.claude/skills/harness-plan/SKILL.md')
        self.write('test-home/.claude/skills/setup-harness/SKILL.md')
        self.write('test-home/.claude/skills/writing-plans/SKILL.md')
        self.write('test-home/.claude/commands/plan.md')
        report = validator.audit(self.root,home=home,tool='claude')
        self.assertEqual(['project','user'],report['skill_conflicts']['harness-plan'])
        self.assertIn('setup-harness',report['skills'])
        self.assertEqual(['harness-plan','writing-plans','plan'],report['workflow_overlaps']['planning'])
        self.assertFalse((self.root/'.claude/harness/.state').exists())

    def test_m3_resume_picks_session_identity(self):
        records = []
        for n in (1,2):
            ident = f'SES-00{n}'
            self.write(f'docs/{ident}.md', f'## Next exact action\nverify task {n}')
            records.append(dict(id=ident,kind='session',path=f'docs/{ident}.md',
                                session_id=f'native-{n}',workspace=str(self.root),task=f'FEAT-00{n}'))
        self.registry(*records)
        context = self.run_hook('session-start',{'session_id':'native-1','source':'resume'}).stdout
        self.assertIn(b'verify task 1',context)
        self.assertNotIn(b'verify task 2',context)
        unknown = self.run_hook('session-start',{'session_id':'unknown','source':'resume'}).stdout
        self.assertIn(b'FEAT-001',unknown)
        self.assertIn(b'FEAT-002',unknown)
        self.assertNotIn(b'verify task',unknown)

    def test_m3_session_title(self):
        self.registry(dict(id='FEAT-012',kind='feature',title='مرتجعات المبيعات'))
        def title(prompt, **event):
            result = self.run_hook('session-title',dict(hook_event_name='UserPromptSubmit',prompt=prompt,**event))
            self.assertEqual(0,result.returncode)
            self.assertTrue(result.stdout.isascii(), 'Claude on Windows must receive ASCII-escaped hook JSON')
            return json.loads(result.stdout)['hookSpecificOutput']['sessionTitle'] if result.stdout else None
        self.assertEqual('proj • Setup Harness',title('/setup-harness token=private'))
        self.assertEqual('proj • Plan • مرتجعات المبيعات',title('/harness-plan FEAT-012 token=private'))
        self.assertEqual('proj • Plan',title('/harness-plan secret=private'))
        self.assertIsNone(title('/harness-plan',session_title='Manual title'))
        self.assertIsNone(title('/harness-plan-extra'))
        self.assertIsNone(title('quote /harness-plan'))
        self.assertFalse((self.root/'.claude/harness/.state').exists())

    def test_m2_incomplete_run_is_resumed(self):
        self.write('docs/.records/runs/DOC-001/run.md','## Resume\nIncomplete: verify tests')
        result = self.run_hook('session-start',{'session_id':'new'})
        self.assertIn(b'Open workflow run DOC-001',result.stdout)

    def test_m1_plan_only_no_project_writes(self):
        self.git_init()
        self.write('price.py', 'pending user edit')
        self.write('.claude/harness/checks.json', '{"checks":[]}')
        def snapshot():
            return {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        before = snapshot()
        start = self.run_hook('session-start', {'session_id':'new'})
        self.assertIn('additionalContext', json.loads(start.stdout)['hookSpecificOutput'])
        self.assertEqual(0, self.bash('git status').returncode)
        self.assertEqual(0, self.stop_hook())
        self.assertEqual(before, snapshot())

    def test_m1_readonly_hooks(self):
        self.write('.claude/harness/checks.json', json.dumps({'checks':[
            {'name':'write', 'command':[sys.executable, '-c', "open('ran','w').close()"]}]}))
        for event, env in [({'permission_mode':'plan'}, {}), ({}, {'HARNESS_READ_ONLY':'1'})]:
            with self.subTest(event=event):
                env['HARNESS_TRACE']='1'
                for command in ('session-start','precompact'):
                    self.assertEqual(0, self.run_hook(command,event,**env).returncode)
                result = subprocess.run([sys.executable,str(BASE/'payload/.claude/harness/tools/check.py'),'--hook'],
                    input=json.dumps(event).encode(), env=self.env(**env), timeout=60)
                self.assertEqual(0, result.returncode)
                self.assertFalse((self.root/'ran').exists())
                self.assertFalse((self.root/'.claude/harness/.state').exists())
                for tool, data in [('Write',{'file_path':str(self.root/'a.py')}),
                                   ('Bash',{'command':'git commit --no-verify'})]:
                    blocked=self.run_hook('guard',dict(event,tool_name=tool,tool_input=data),**env)
                    self.assertEqual(2, blocked.returncode)
                self.assertFalse((self.root/'.claude/harness/.state').exists())
        plan={'permission_mode':'plan','tool_name':'Write'}  # Claude Code writes its plan file outside the project
        self.assertEqual(0,self.run_hook('guard',dict(plan,tool_input={'file_path':str(self.root.parent/'plans/p.md')})).returncode)
        self.assertEqual(2,self.run_hook('guard',dict(plan,tool_input={'file_path':str(self.root/'docs/p.md')})).returncode)
        self.assertEqual(2,self.run_hook('guard',dict(plan,tool_input={})).returncode)
        self.assertEqual(0, self.stop_hook())
        self.assertTrue((self.root/'ran').exists())

    def test_hooks_record_when_they_ran(self):
        self.write('.claude/harness/checks.json','{"checks": []}')
        settings=json.loads((BASE/'payload/.claude/harness/settings.harness.json').read_text(encoding='utf-8'))
        self.settings('settings.json',settings)
        self.assertIn('no recorded run',self.audit().stdout)
        self.bash('git status',HARNESS_TRACE='1'); self.run_hook('session-start',{'session_id':'s1'},HARNESS_TRACE='1')
        subprocess.run([sys.executable,str(BASE/'payload/.claude/harness/tools/check.py'),'--hook'],input=b'{}',env=self.env(HARNESS_TRACE='1'),timeout=60)
        seen={p['check'].split()[0]:p.get('seen') for p in json.loads(self.audit('--json').stdout)['presence']}
        self.assertTrue(seen['PreToolUse'] and seen['SessionStart'] and seen['Stop']); self.assertIsNone(seen['PreCompact'])
        (self.root/'.claude/harness/.state/hooks-seen.json').unlink(); (self.root/'.claude/harness/.state/hooks-seen.json').mkdir()
        self.assertEqual(2,self.bash('git commit --no-verify').returncode)  # a failed record changes nothing
        self.assertEqual([],list((self.root/'.claude/harness/.state').glob('hooks-seen*.tmp')))
    def test_probe_keeps_no_values(self):
        r=self.run_hook('probe',{'hook_event_name':'preToolUse','toolName':'edit','cwd':str(self.root),
                                 'toolArgs':{'path':'src/private.py','env':['ghp_'+'Z'*36],'count':3}})
        self.assertEqual((0,b''),(r.returncode,r.stdout))
        line=(self.root/'.claude/harness/.state/probe.jsonl').read_text(encoding='utf-8'); row=json.loads(line)
        self.assertEqual(('preToolUse','edit'),(row['event'],row['tool']))
        self.assertEqual({'path':'str','env':['str'],'count':'int'},row['input']['toolArgs'])
        for value in ('private','ZZZ',self.root.name+'/'): self.assertNotIn(value,line)
    def test_audit_any_agent(self):
        self.git_init(); self.write('.agents/skills/harness-workflow/SKILL.md','x')
        report=json.loads(self.audit('--json').stdout)
        self.assertEqual('any',report['tool'])
        self.assertEqual(['skills in .agents/skills'],[p['check'] for p in report['presence'] if p['ok']])
        self.write('AGENTS.md','Read .claude/harness/POLICY.md\n')
        self.write('.claude/harness/checks.json',json.dumps({'checks':[{'name':'t','command':'x'}]}))
        self.registry(dict(id='SES-001',kind='session',path='x.md',status='recorded',owner='t',updated='2026-12-12',links=[]))
        templates=BASE/'payload/.claude/harness/templates'
        self.write('.git/hooks/pre-commit',(templates/'pre-commit').read_text(encoding='utf-8'))
        self.write('.github/workflows/harness.yml',(templates/'harness-ci.yml').read_text(encoding='utf-8'))
        report=json.loads(self.audit('--json').stdout)
        self.assertTrue(all(p['ok'] for p in report['presence']),report['presence']); self.assertEqual([],report['actions'])
    def test_check_ignores_guard_key(self):
        p=self.root/'.claude/harness/checks.json'; p.parent.mkdir(parents=True)
        p.write_text(json.dumps({'checks':[{'name':'ok','command':[sys.executable,'-c','print(1)']}],'guard':{'exempt':['**']}}),encoding='utf-8')
        r=subprocess.run([sys.executable,str(BASE/'payload/.claude/harness/tools/check.py'),'--root',str(self.root)],capture_output=True,text=True,timeout=60)
        self.assertEqual(0,r.returncode,r.stderr); self.assertIn('PASS ok',r.stdout)

class LayoutTests(unittest.TestCase):
    """The 2.x layout and the move from a real 1.13.1 install."""
    @classmethod
    def setUpClass(cls):
        cls.shared=tempfile.TemporaryDirectory(); cls.addClassCleanup(cls.shared.cleanup)
        cls.old=Path(cls.shared.name)
        archive=subprocess.run(['git','-C',str(BASE),'archive','--format=zip','-o',str(cls.old/'old.zip'),'v1.13.1','payload','tools','VERSION'],
                               capture_output=True)
        cls.available=archive.returncode==0
        if cls.available: shutil.unpack_archive(cls.old/'old.zip',cls.old)
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'proj'; self.root.mkdir()
    def write(self,rel,text):
        p=self.root/rel; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(text.encode('utf-8'))
    def read(self,rel): return (self.root/rel).read_text(encoding='utf-8')
    def git(self,*args,check=True):
        return subprocess.run(['git','-C',str(self.root),'-c','user.name=t','-c','user.email=t@example.com',*args],check=check,
                              capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=120)
    def update(self,apply=True,tool='claude'):
        import contextlib,io
        out=io.StringIO()
        with contextlib.redirect_stdout(out): installer.install(BASE/'payload',self.root,apply,tool,update=True)
        return out.getvalue()
    def files(self):
        """Every file except git's own and the harness state, where backups stay after a rollback."""
        return {k:v for k,v in snapshot(self.root).items() if '.state' not in Path(k).parts
                and (Path(k).parts[0]!='.git' or Path(k).name=='pre-commit')}
    def legacy(self,tool='claude'):
        if not self.available: self.skipTest('tag v1.13.1 is not in this checkout')
        subprocess.run([sys.executable,'-B',str(self.old/'tools/install.py'),'--target',str(self.root),'--tool',tool,'--apply'],
                       check=True,capture_output=True,timeout=120)
        self.git('init','-q')
        self.write('.gitignore','.harness/\n')
        self.write('.harness/check-state.json','{}')
        if tool=='claude': shutil.copy(self.root/'docs/harness/settings.harness.json',self.root/'.claude/settings.json')
        hook=self.root/'.git/hooks/pre-commit'; hook.parent.mkdir(exist_ok=True)
        shutil.copy(self.root/'docs/harness/templates/pre-commit',hook); hook.chmod(0o755)
        self.write('check_me.py',"import os,sys\nsys.exit(os.path.exists('BAD'))\n")
        self.write('docs/harness/checks.json',json.dumps({'checks':[{'name':'own','command':[sys.executable,'check_me.py'],'on':['stop']}]}))
        self.write('.github/workflows/harness.yml','run: python tools/harness/validate.py --root .\n')
        self.write('CLAUDE.md','Read docs/harness/POLICY.md and docs/harness/LESSONS.md.\r\nRun `python tools\\harness\\check.py`.\r\n')
        self.write('CHANGELOG.md','- added tools/harness/check.py\n')
        self.write('docs/notes.md','[plan](harness/runs/FEAT-001/plan.md#risks) [policy](harness/POLICY.md) [gone](harness/none.md)\n')
        self.write('docs/harness/templates/bug.md','our own bug template\n')
        self.write('tools/harness/mine.py','print("ours")\n')
        for name in ('spec','plan','tasks','run'):
            self.write(f'docs/harness/runs/FEAT-001/{name}.md',f'{name}: see [notes](../../../notes.md). Ran python tools/harness/validate.py\n')
        def record(id,kind,path,status,links,**kw):
            return dict(id=id,kind=kind,path='docs/harness/'+path,status=status,owner='t',updated='2026-12-08',links=links,**kw)
        self.write('docs/harness/evidence/EVD-001.md','passed\n'); self.write('docs/harness/closures/CLOSE-001.md','accepted\n')
        self.write('docs/harness/registry.json',json.dumps({'schema_version':1,'artifacts':[
            record('FEAT-001','feature','runs/FEAT-001/spec.md','closed',['REQ-001','TASK-001','EVD-001','CLOSE-001'],revision='abc123'),
            record('REQ-001','requirement','runs/FEAT-001/spec.md','satisfied',['TASK-001','EVD-001']),
            record('TASK-001','task','runs/FEAT-001/tasks.md','done',['REQ-001']),
            record('EVD-001','evidence','evidence/EVD-001.md','recorded',['FEAT-001','REQ-001'],revision='abc123',result='pass'),
            record('CLOSE-001','closure','closures/CLOSE-001.md','accepted',['FEAT-001','EVD-001'],revision='abc123',decision='accepted')]},indent=2))
        self.git('add','-A'); self.git('commit','-qm','1.x','--no-verify')

    def test_paths_move_as_documented(self):
        for old,new in (('docs/harness/registry.json','docs/.records/registry.json'),('docs/harness/LESSONS.md','docs/.records/LESSONS.md'),
                        ('docs/harness/STATUS.md','docs/STATUS.md'),('docs/harness/bugs/BUG-001.md','docs/bugs/BUG-001.md'),
                        ('docs/harness/runs/FEAT-1/spec.md','docs/features/FEAT-1/spec.md'),('docs/harness/runs/R-1/run.md','docs/.records/runs/R-1/run.md'),
                        ('docs/harness/POLICY.md','.claude/harness/POLICY.md'),('docs/harness/templates/bug.md','.claude/harness/templates/bug.md'),
                        ('docs/harness-old/x.md','docs/harness-old/x.md'),('my/docs/harness.md','my/docs/harness.md')):
            self.assertEqual(new,validator.relocate(old))
        self.assertEqual('tools/harness/check.py',validator.relocate('tools/harness/check.py'))
        self.assertEqual('.agents/harness/tools/check.py',validator.relocate('tools/harness/check.py',True,'.agents/harness'))
        self.assertEqual(r'py C:\\p\\.claude\\harness\\tools\\hooks.py guard',validator.relocate(r'py C:\\p\\tools\\harness\\hooks.py guard',True))
        self.assertEqual(r'docs\.records\LESSONS.md, tools\harness\a.py',validator.relocate(r'docs\harness\LESSONS.md, tools\harness\a.py'))
    def test_new_install_adds_only_the_agent_folder(self):
        for tool,folder in (('claude','.claude'),('codex','.agents'),('antigravity','.agents'),('any','.agents')):
            with self.subTest(tool):
                target=self.root/tool; installer.install(BASE/'payload',target,True,tool)
                self.assertEqual([folder],[p.name for p in target.iterdir()])
                self.assertTrue((target/folder/'harness/.gitignore').is_file())
                if folder=='.agents':
                    stray=[p for p in target.rglob('*') if p.is_file() and b'.claude/harness' in p.read_bytes()]
                    self.assertEqual([],stray)
                run=subprocess.run([sys.executable,'-B',str(target/folder/'harness/tools/validate.py'),'--root',str(target)],capture_output=True,timeout=60)
                self.assertEqual(0,run.returncode,run.stdout)
    def test_two_agents_share_one_harness(self):
        for first,second in (('claude','codex'),('codex','claude')):
            with self.subTest(first):
                target=self.root/first
                installer.install(BASE/'payload',target,True,first); installer.install(BASE/'payload',target,True,second)
                self.assertEqual(1,sum((target/e).is_dir() for e in installer.ENGINES))
                for folder in ('.claude/skills','.agents/skills'): self.assertTrue((target/folder/'harness-workflow/SKILL.md').is_file())
                self.assertEqual(0,installer.install(BASE/'payload',target,True,second,update=True))
    def test_ignored_agent_folder_warns(self):
        self.git('init','-q'); self.assertNotIn('git ignores',self.update(False))
        self.write('.gitignore','.claude/\n'); self.assertIn('git ignores .claude/harness/',self.update(False))
    def test_records_start_on_first_use(self):
        installer.install(BASE/'payload',self.root,True)
        registry=json.loads((BASE/'payload/.claude/harness/templates/registry.json').read_text(encoding='utf-8'))
        self.write('docs/.records/registry.json',json.dumps(registry))
        self.assertEqual([],validator.validate(self.root)[0])
        self.write('note.md','x\n')
        registry['artifacts'].append(dict(id='DOC-001',kind='document',path='note.md',status='active',owner='t',updated='2026-12-08',links=[]))
        self.write('docs/.records/registry.json',json.dumps(registry))
        self.git('init','-q'); self.git('add','-A'); self.git('commit','-qm','x'); base=self.git('rev-parse','HEAD').stdout.strip()
        self.assertEqual([],validator.validate(self.root)[0])
        (self.root/'docs/.records/registry.json').unlink()
        self.assertTrue(any('missing' in e for e in validator.validate(self.root)[0]))  # lost, not "no records yet"
        self.git('commit','-qam','drop the records')
        self.assertTrue(any('missing' in e for e in validator.validate(self.root,strict=True,base=base)[0]))

    def test_move_needs_update(self):
        self.legacy(); before=self.files()
        with self.assertRaisesRegex(ValueError,'--update'): installer.install(BASE/'payload',self.root,True)
        self.assertEqual(before,self.files())
    def test_move_and_rollback(self):
        import re
        from unittest import mock
        self.legacy(); before=self.files()
        shown=self.update(False)
        self.assertEqual(before,self.files())
        for text in ('docs/harness/registry.json -> docs/.records/registry.json','update paths in: .claude/settings.json',
                     'update paths in: .git/hooks/pre-commit','tools/harness/mine.py','templates/bug.md'): self.assertIn(text,shown)
        # A hook that points at a missing script blocks the agent, so at every step each hook script must exist.
        real,steps=installer.write_file,[]
        def checked(*args):
            real(*args); steps.append(args[1])
            for name in ('.claude/settings.json','.git/hooks/pre-commit'):
                scripts=re.findall(r'(?:tools/harness|\.claude/harness/tools)/\w+\.py',self.read(name))
                self.assertTrue(scripts); self.assertEqual([],[s for s in scripts if not (self.root/s).is_file()],args[1])
        with mock.patch.object(installer,'write_file',checked): self.update()
        self.assertGreater(len(steps),50)
        self.assertFalse((self.root/'docs/harness').exists())
        self.assertEqual(['mine.py'],[p.name for p in (self.root/'tools/harness').iterdir()])
        self.assertEqual({'spec.md','plan.md','tasks.md'},{p.name for p in (self.root/'docs/features/FEAT-001').iterdir()})
        self.assertIn('Ran python tools/harness/validate.py',self.read('docs/features/FEAT-001/spec.md'))  # what really ran
        self.assertIn('](../../notes.md)',self.read('docs/features/FEAT-001/spec.md'))
        self.assertEqual('[plan](features/FEAT-001/plan.md#risks) [policy](../.claude/harness/POLICY.md) [gone](harness/none.md)\n',self.read('docs/notes.md'))
        self.assertIn(b'Read .claude/harness/POLICY.md and docs/.records/LESSONS.md.\r\n',(self.root/'CLAUDE.md').read_bytes())
        self.assertIn(b'`python .claude\\harness\\tools\\check.py`',(self.root/'CLAUDE.md').read_bytes())
        self.assertEqual('- added tools/harness/check.py\n',self.read('CHANGELOG.md'))
        self.assertIn('.claude/harness/tools/validate.py',self.read('.github/workflows/harness.yml'))
        self.assertEqual('our own bug template\n',self.read('.claude/harness/templates/bug.md'))
        journal=next((self.root/'.claude/harness/.state/updates').iterdir())
        self.assertTrue((journal/'new/.claude/harness/templates/bug.md').is_file())
        self.assertIn('own',self.read('.claude/harness/checks.json'))
        self.assertTrue((self.root/'.claude/harness/.state/legacy/harness/check-state.json').is_file())
        self.assertNotIn('.state',self.git('status','--porcelain','-uall').stdout)
        self.assertEqual([],validator.validate(self.root)[0])
        strict=subprocess.run([sys.executable,'-B',str(self.root/'.claude/harness/tools/validate.py'),'--root',str(self.root),'--strict','--base',self.git('rev-parse','HEAD').stdout.strip()],
                              capture_output=True,text=True,encoding='utf-8',timeout=60)
        self.assertEqual(0,strict.returncode,strict.stdout+strict.stderr)  # the 1.x closure stays historical
        moved=self.files(); self.assertIn('0 new, 0 updated',self.update()); self.assertEqual(moved,self.files())
        installer.rollback(self.root,journal.name,True)
        self.assertEqual(before,self.files()); self.assertTrue((self.root/'.harness/check-state.json').is_file())
        self.assertEqual('',self.git('status','--porcelain','--','docs','tools','CLAUDE.md','.claude/settings.json').stdout)
    def test_hooks_and_commits_work_after_the_move(self):
        self.legacy(); self.update()
        settings=json.loads(self.read('.claude/settings.json'))
        guard=settings['hooks']['PreToolUse'][1]['hooks'][0]['args']
        run=subprocess.run([sys.executable,'-B',*[a.replace('${CLAUDE_PROJECT_DIR}',str(self.root)) for a in guard]],
                           input=json.dumps({'session_id':'s','tool_name':'Bash','tool_input':{'command':'git commit --no-verify'}}).encode(),
                           capture_output=True,timeout=60,env={**os.environ,'CLAUDE_PROJECT_DIR':str(self.root)})
        self.assertEqual(2,run.returncode); self.assertIn(b'no-verify',run.stderr)
        self.write('BAD',''); self.git('add','-A'); blocked=self.git('commit','-m','x',check=False)
        self.assertNotEqual(0,blocked.returncode); self.assertIn('FAIL own',blocked.stdout+blocked.stderr)
        (self.root/'BAD').unlink(); self.git('add','-A'); done=self.git('commit','-m','x',check=False)
        self.assertEqual(0,done.returncode,done.stdout+done.stderr)
    def test_failed_move_restores_the_project(self):
        from unittest import mock
        self.legacy(); before=self.files()
        with mock.patch.object(installer.migrate,'problems',return_value=['broken']):
            with self.assertRaisesRegex(ValueError,'undone'): self.update()
        self.assertEqual(before,self.files())
        real=installer.write_file
        def full(target,name,data):
            if name=='CLAUDE.md' and b'.claude/harness/POLICY' in data: raise OSError('disk full')
            real(target,name,data)
        with mock.patch.object(installer,'write_file',full):
            with self.assertRaisesRegex(ValueError,'disk full'): self.update()
        self.assertEqual(before,self.files())
    def test_move_stops_on_a_taken_destination(self):
        self.legacy(); self.write('docs/features/FEAT-001/spec.md','mine\n'); before=self.files()
        with self.assertRaisesRegex(ValueError,'nothing was changed'): self.update()
        self.assertEqual(before,self.files())
    def test_rollback_stops_after_later_edits(self):
        self.legacy(); self.update()
        journal=next((self.root/'.claude/harness/.state/updates').iterdir()).name
        self.write('docs/.records/registry.json','{}'); before=self.files()
        with self.assertRaisesRegex(ValueError,'changed after upgrade'): installer.rollback(self.root,journal,True)
        self.assertEqual(before,self.files())
    def test_move_for_other_agents(self):
        self.legacy('antigravity')
        self.write('.agents/hooks.json',json.dumps({'g':{'command':'python C:\\p\\tools\\harness\\hooks.py guard'}}))
        self.update(tool='antigravity')
        self.assertEqual('python C:\\p\\.agents\\harness\\tools\\hooks.py guard',json.loads(self.read('.agents/hooks.json'))['g']['command'])
        self.assertFalse((self.root/'.claude').exists()); self.assertTrue((self.root/'.agents/harness/POLICY.md').is_file())
        self.assertEqual([],validator.validate(self.root)[0])


danger=hooks.danger()

class DangerTests(unittest.TestCase):
    """danger.py: which commands are refused, asked about, or left alone. The commands are only read, never run."""
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(); cls.addClassCleanup(cls.temp.cleanup)
        cls.root=Path(cls.temp.name).resolve()/'proj'; cls.root.mkdir()
        def write(rel,text='x\n'):
            p=cls.root/rel; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(text,encoding='utf-8')
        cls.git('init','-q','-b','main')
        write('.gitignore','dist/\nnode_modules/\n'); write('src/a.py'); write('src/ملف.py'); write('clean.py'); write('old/keep.txt')
        for i in range(15): write(f'many/f{i}.txt')
        cls.git('add','-A'); cls.git('commit','-qm','one')
        cls.git('branch','merged'); cls.git('checkout','-qb','work'); write('w.py'); cls.git('add','-A'); cls.git('commit','-qm','two')
        cls.git('checkout','-q','main')
        write('src/a.py','changed\n'); write('new.txt'); write('dist/app.js'); write('node_modules/x/i.js')
    @classmethod
    def git(cls,*args):
        subprocess.run(['git','-C',str(cls.root),'-c','user.name=t','-c','user.email=t@example.com',*args],check=True,capture_output=True)
    def level(self,command,shell='bash',cwd=None):
        found=danger.check(command,self.root,cwd,(shell,)); return found[0].level if found else None
    def expect(self,level,commands,shell='bash'):
        for command in commands:
            with self.subTest(command): self.assertEqual(level,self.level(command,shell))

    def test_refused(self):
        self.expect('deny',('rm -rf /','rm -rf /*','sudo rm -fr ~','rm -rf ~/','rm -r $HOME','rm -rf "${HOME}"/*','rm -rf .','rm -rf ./*','rm -rf *','rm -rf ..',
            'rm -rf .git','rm --recursive --force .git/','cd src && rm -rf ..','rm -rf src/../.git','ls; rm -rf /','true && (rm -rf /)','bash -c "rm -rf /"',
            'bash -lc "cd / && rm -rf *"','echo a#b && rm -rf /','echo $(rm -rf /)','rm -rf / # all of it','bash <<EOF\nrm -rf /\nEOF','find / -delete','find ~ -exec rm -rf {} \\;',
            'git push --force','git push -f origin main','git push origin +main','git push -uf origin main','git -C . push origin main --force','git push --mirror',
            'psql -c "DROP DATABASE shop"','psql <<SQL\ndrop database shop;\nSQL','echo "drop database x" | mysql','dropdb shop','mkfs.ext4 /dev/sda1','dd if=/dev/zero of=/dev/sda',
            'cat x > /dev/sda','docker exec db rm -rf /','ssh host "rm -rf /"','eval "rm -rf /"','rm -rf /etc'))
        self.expect('deny',('Remove-Item -Recurse -Force C:\\','Remove-Item $env:USERPROFILE -Recurse','rm -r -fo ~','ri -rec .git','cmd /c "rd /s /q C:\\"',
            'Remove-Item -Path .\\* -Recurse','rd /s /q C:\\Windows','powershell -Command "Remove-Item -Recurse -Force ."') if os.name=='nt' else (),'powershell')
    def test_asked(self):
        self.expect('ask',('rm -rf src','rm -r old','sudo rm -rf src','rm -rf "$DIR"','rm -rf $BUILD/','rm -rf src/*','rm many/*','cd many && rm *.txt','git ls-files | xargs rm',
            'find . -delete','find src -name "*.py" -delete','find . -type f -exec rm {} +','git reset --hard','git reset --hard origin/main','git clean -fd','git clean -xdf','git clean -f --  new.txt',
            'git branch -D work','git branch -d -f work','git checkout -- .','git checkout .','git checkout -f','git checkout src/a.py','git restore src/a.py','git restore .','git switch -f work',
            'git push --force-with-lease','git push origin --delete work','git push origin :work','git stash drop','git stash clear','git filter-branch --all','git reflog expire --all',
            'psql -c "DROP TABLE users"','mysql -e "TRUNCATE orders"','sqlite3 a.db "DELETE FROM users"','sqlite3 a.db "delete from t; select 1 where 1"','psql -c "UPDATE users SET admin=true"',
            'docker volume rm data','docker compose down -v','docker-compose down --volumes','docker system prune -af','terraform destroy','terraform apply -destroy','kubectl delete ns prod',
            'npx prisma migrate reset','php artisan migrate:fresh','python manage.py flush','dotnet ef database drop','aws s3 rm s3://b --recursive','redis-cli flushall','rsync -a --delete a/ b/',
            '(cd /tmp && ls); rm -rf old'))
        self.expect('ask',('Remove-Item -Recurse src','Remove-Item src -Recurse -Force','rm -r src','rd /s /q src','Get-ChildItem | Remove-Item -Force','Remove-Item old, src -Recurse',
            'Get-ChildItem src | ForEach-Object { Remove-Item $_ -Recurse }','git reset --hard'),'powershell')
    def test_ordinary_work_is_left_alone(self):
        self.expect(None,('rm tmp.txt','rm -f a.log b.log','rm *.pyc','rm -rf node_modules','rm -rf dist 2>/dev/null','rm -rf ./dist node_modules','rm -rf src/__pycache__','find . -name "*.pyc" -delete',
            'find . -name "__pycache__" -exec rm -rf {} +','find . -name "*.py"','git restore --staged src/a.py','git restore clean.py','git checkout work','git checkout -b new','git checkout -- clean.py',
            'git reset src/a.py','git reset --soft HEAD~1','git clean -n','git clean -nfd','git branch -d merged','git branch -D merged','git push','git push -u origin main','git push origin main --tags',
            'git stash','git stash pop','git commit -m "rm -rf / and git reset --hard"','git commit -F - <<EOF\nremove rm -rf /\nEOF','git log --grep "drop database"','echo "rm -rf /"','grep -rn "git push --force" .',
            'psql -c "DELETE FROM t WHERE id=1"','psql -c "SELECT 1"','psql -c "UPDATE t SET a=1 WHERE id=2"','docker compose down','docker ps','terraform plan','kubectl get pods','kubectl delete pod x --dry-run=client',
            'npm run build','rm --help','cp -r a b','mv src lib','git worktree list','# rm -rf /','git rm --cached new.txt','rmdir empty'))
        self.expect(None,('Remove-Item a.txt','Remove-Item -Force a.txt -ErrorAction SilentlyContinue','Remove-Item -Recurse -Force node_modules','Remove-Item -Recurse src -WhatIf','Get-ChildItem C:\\ -Recurse',
            'Write-Host "Remove-Item -Recurse C:\\"'),'powershell')
    def test_message_says_what_is_lost(self):
        text=danger.message(danger.check('git reset --hard',self.root)); self.assertIn('src/a.py',text); self.assertIn('git stash',text)
        text=danger.message(danger.check('git clean -fd',self.root)); self.assertIn('new.txt',text); self.assertNotIn('dist',text)
        self.assertIn('2 files, 1 of them not committed',danger.message(danger.check('rm -rf src',self.root)))
        self.assertIn('work: 1 commits',danger.message(danger.check('git branch -D work',self.root)))
        self.assertTrue((self.root/'src/a.py').is_file())
    def test_folder_of_the_call_is_used(self):
        self.assertEqual('ask',self.level('rm -rf *',cwd=self.root/'src')); self.assertEqual('deny',self.level('rm -rf ..',cwd=self.root/'src'))
        outside=Path(self.temp.name).resolve()/'scratch'; self.assertIsNone(self.level(f'rm -rf "{outside.as_posix()}"'))  # a temp folder
    def test_rewrite(self):
        old='\n'.join(f'line {i}' for i in range(100))
        self.assertEqual((60,100),danger.rewrite(old,'\n'.join(f'line {i}' for i in range(40))))
        self.assertIsNone(danger.rewrite(old,old+'\nmore')); self.assertIsNone(danger.rewrite(old,'\n'.join('  '+l for l in old.splitlines())))
        self.assertIsNone(danger.rewrite('a\nb\nc',''))


class EnableTests(unittest.TestCase):
    """install.py --enable rules,hooks: turned on by the installer, with the user's content kept and a full rollback."""
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()/'proj'; self.root.mkdir()
    def install(self,enable='rules,hooks',tool='claude',apply=True,update=False):
        out=io.StringIO()
        with contextlib.redirect_stdout(out): installer.install(BASE/'payload',self.root,apply,tool,'project',update,enable)
        return out.getvalue()
    def put(self,rel,text):
        p=self.root/rel; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(text.encode('utf-8')); return p
    def files(self):
        return {p.relative_to(self.root).as_posix():p.read_bytes() for p in self.root.rglob('*') if p.is_file() and '.state' not in p.parts}
    def undo(self,out):
        with contextlib.redirect_stdout(io.StringIO()): installer.rollback(self.root,re.search(r'--rollback (\S+)',out)[1],True)

    def test_claude_new_project(self):
        out=self.install()
        self.assertEqual((self.root/'.claude/harness/CLAUDE.fragment.md').read_bytes(),(self.root/'.claude/rules/harness.md').read_bytes())
        settings=json.loads((self.root/'.claude/settings.json').read_text(encoding='utf-8'))
        self.assertEqual({'PreToolUse','UserPromptSubmit','SessionStart','PreCompact','Stop'},set(settings['hooks']))
        self.assertFalse((self.root/'CLAUDE.md').exists()); self.assertFalse((self.root/'AGENTS.md').exists())
        before=self.files(); self.install(update=True); self.assertEqual(before,self.files())  # twice changes nothing
        self.undo(out); self.assertEqual({'.claude/harness/checks.json'},set(self.files()))  # project data stays
    def test_preview_writes_nothing(self):
        out=self.install(apply=False); self.assertEqual({},self.files())
        self.assertIn('settings.json',out); self.assertIn('harness.md',out)
    def test_user_settings_are_kept(self):
        mine={'model':'x','permissions':{'allow':['Bash(git push *)','Bash(ls)'],'defaultMode':'plan'},'hooks':{'PreToolUse':[{'matcher':'Bash','hooks':[{'type':'command','command':'mine'}]}]},'اسم':'قيمة'}
        path=self.put('.claude/settings.json',json.dumps(mine,indent=4,ensure_ascii=False).replace('\n','\r\n')); old=path.read_bytes()
        self.put('CLAUDE.md','# mine\n'); out=self.install()
        raw=path.read_bytes().decode('utf-8'); new=json.loads(raw)
        self.assertIn('\r\n    "model"',raw); self.assertIn('قيمة',raw); self.assertEqual('plan',new['permissions']['defaultMode'])
        self.assertEqual(mine['hooks']['PreToolUse'][0],new['hooks']['PreToolUse'][0]); self.assertEqual(4,len(new['hooks']['PreToolUse']))
        self.assertIn('Bash(git push *)',new['permissions']['allow']); self.assertNotIn('Bash(git push *)',new['permissions']['ask'])
        self.assertIn('your own rule stays: allow Bash(git push *)',out)
        self.undo(out); self.assertEqual(old,path.read_bytes()); self.assertEqual({'CLAUDE.md','.claude/settings.json','.claude/harness/checks.json'},set(self.files()))
    def test_broken_settings_stop_before_writing(self):
        for text in ('{ // note\n}','[]','{"hooks": []}'):
            self.put('.claude/settings.json',text); before=self.files()
            with self.assertRaises(ValueError): self.install()
            self.assertEqual(before,self.files())
        with self.assertRaises(ValueError): self.install('everything')
        with self.assertRaises(ValueError): installer.install(BASE/'payload',self.root,False,'claude','user',False,'rules')
    def test_agents_block(self):
        path=self.put('AGENTS.md','# My rules\r\nkeep me\r\n'); old=path.read_bytes()
        out=self.install(tool='any'); text=path.read_bytes().decode('utf-8')
        self.assertTrue(text.startswith('# My rules\r\nkeep me\r\n')); self.assertIn('.agents/harness/POLICY.md',text); self.assertNotIn('.claude/harness/',text)
        self.assertIn('hooks: any has none',out); self.assertEqual(text.count('\n'),text.count('\r\n'))
        path.write_bytes((text+'\r\nafter\r\n').encode('utf-8')); before=self.files()
        self.install('',tool='any',update=True); self.assertEqual(before,self.files())
        path.write_bytes(text.encode('utf-8')); self.undo(out); self.assertEqual(old,path.read_bytes())
    def test_agents_block_update(self):
        self.install('rules',tool='codex'); path=self.root/'AGENTS.md'; now=path.read_text(encoding='utf-8')
        old=subprocess.run(['git','-C',str(BASE),'show','v2.0.0:payload/.claude/harness/CLAUDE.fragment.md'],capture_output=True)
        if old.returncode: self.skipTest('tag v2.0.0 not available')
        block=re.search(r'(<!-- harness:start.*?-->\n)(.*)(\n<!-- harness:end -->)',now,re.S)
        older=old.stdout.decode('utf-8').replace('\r\n','\n').replace('.claude/harness','.agents/harness').strip('\n')
        path.write_text('top\n\n'+block[1]+older+block[3]+'\nbottom\n',encoding='utf-8',newline='\n')
        self.install('',tool='codex',update=True); text=path.read_text(encoding='utf-8')
        self.assertIn(block[2],text); self.assertTrue(text.startswith('top\n')); self.assertTrue(text.endswith('\nbottom\n'))
        path.write_text(text.replace('Do no damage','My own words'),encoding='utf-8',newline='\n'); before=self.files()
        self.assertIn('was changed in this project',self.install('rules',tool='codex',update=True)); self.assertEqual(before,self.files())
    def test_antigravity_hooks_have_absolute_paths(self):
        self.put('.agents/hooks.json','{"mine": {"Stop": []}}'); self.install(tool='antigravity')
        data=json.loads((self.root/'.agents/hooks.json').read_text(encoding='utf-8'))
        self.assertEqual(['mine','harness-guard','harness-session','harness-checks'],list(data))
        command=data['harness-guard']['PreToolUse'][0]['hooks'][0]['command']
        self.assertIn(f'"{(self.root/".agents/harness/tools/hooks.py").as_posix()}" guard',command)
        r=subprocess.run(command,shell=True,input=json.dumps({'toolCall':{'name':'run_command','args':{'CommandLine':'git push --force'}},'workspacePaths':[str(self.root)]}).encode(),capture_output=True,timeout=60)
        self.assertEqual('deny',json.loads(r.stdout)['decision'],r.stderr)
    def test_installed_claude_hook_runs(self):
        self.install(); hook=json.loads((self.root/'.claude/settings.json').read_text(encoding='utf-8'))['hooks']['PreToolUse'][1]['hooks'][0]
        args=[a.replace('${CLAUDE_PROJECT_DIR}',str(self.root)) for a in hook['args']]
        r=subprocess.run([hook['command'],*args],input=json.dumps({'tool_name':'Bash','tool_input':{'command':'rm -rf .git'}}).encode(),capture_output=True,timeout=60,env={**os.environ,'CLAUDE_PROJECT_DIR':str(self.root)})
        self.assertEqual(2,r.returncode); self.assertIn(b'git history',r.stderr)
    def test_older_copy_is_reported(self):
        self.put('CLAUDE.md','Read .claude/harness/POLICY.md\n'); self.assertIn('Remove that older copy',self.install('rules'))
        self.assertFalse((self.root/'.claude/settings.json').exists())


class DamageHookTests(HookTests):
    """The whole hook: the same answer from Bash, PowerShell, lean-ctx and Antigravity."""
    def answer(self,event,**env):
        r=self.run_hook('guard',event,**env)
        if r.returncode==2: return 'deny'
        self.assertEqual(0,r.returncode,r.stderr); out=json.loads(r.stdout) if r.stdout.strip() else {}
        return {'force_ask':'ask','deny':'deny',None:None}[out.get('decision')] or out.get('hookSpecificOutput',{}).get('permissionDecision')
    def test_every_shell(self):
        self.git_init(); self.write('src/a.py'); self.write('other.txt')
        table={'deny':['rm -rf /','rm -rf ~','rm -rf .git','git push --force','psql -c "DROP DATABASE shop"'],
               'ask':['rm -rf src','git reset --hard HEAD~1','git clean -fd','git branch -D work','psql -c "DROP TABLE a"','psql -c "TRUNCATE a"','psql -c "DELETE FROM a"','docker volume rm x','terraform destroy'],
               None:['rm other.txt','git restore --staged src/a.py','git status','npm test']}
        for level,commands in table.items():
            for command in commands:
                events={'Bash':{'tool_name':'Bash','tool_input':{'command':command}},'PowerShell':{'tool_name':'PowerShell','tool_input':{'command':command}},
                        'ctx_shell':{'tool_name':'mcp__lean-ctx__ctx_shell','tool_input':{'command':command,'cwd':str(self.root)}},
                        'Antigravity':{'toolCall':{'name':'run_command','args':{'CommandLine':command}},'workspacePaths':[str(self.root)]}}
                for shell,event in events.items():
                    with self.subTest(shell=shell,command=command): self.assertEqual(level,self.answer({'session_id':'s','cwd':str(self.root),**event}))
        self.assertTrue((self.root/'src/a.py').is_file())
        self.assertIsNone(self.answer({'tool_name':'Bash','tool_input':{'command':'rm -rf /'}},HARNESS_HOOKS='off'))
    def test_drastic_rewrite_is_asked(self):
        text=''.join(f'line {i}\n' for i in range(100)); self.write('notes.md',text); self.write('docs/STATUS.md',text)
        def write(path,content,tool='Write',**data): return self.answer({'tool_name':tool,'tool_input':{'file_path':str(self.root/path),**({'content':content} if tool=='Write' else data)}})
        self.assertEqual('ask',write('notes.md','new\n')); self.assertIsNone(write('notes.md',text+'more\n')); self.assertIsNone(write('docs/STATUS.md','new\n'))
        self.assertEqual('ask',write('notes.md','',tool='Edit',old_string=text[:600],new_string=''))
        self.assertIsNone(write('notes.md','',tool='Edit',old_string='line 5\n',new_string='x\n'))
        self.assertIn('removes 100 of the 100 lines',self.run_hook('guard',{'tool_name':'Write','tool_input':{'file_path':str(self.root/'notes.md'),'content':'new'}}).stdout.decode('utf-8'))
# inherited tests already run in HookTests
for _name in [n for n in dir(HookTests) if n.startswith('test_')]: setattr(DamageHookTests,_name,None)
del _name

class RoutingTests(unittest.TestCase):
    """The words users say are in the descriptions, and the routing sentences stay a usable set."""
    def test_cases_file(self):
        cases=json.loads((BASE/'tests/routing-cases.json').read_text(encoding='utf-8'))['cases']
        self.assertGreaterEqual(len(cases),40); self.assertEqual(len(cases),len({c['say'] for c in cases}))
        self.assertLessEqual({r for c in cases for r in c['route']},{'workflow','staged','later','bug','small-edit','status','question','plan','review','release','handover','ask'})
    def test_descriptions_have_arabic_words(self):
        arabic=[p.parent.name for p in (BASE/'payload/.claude/skills').glob('*/SKILL.md') if re.search('[؀-ۿ]',p.read_text(encoding='utf-8').split('---',2)[1])]
        self.assertGreaterEqual(len(arabic),17)

if __name__=='__main__': unittest.main()
