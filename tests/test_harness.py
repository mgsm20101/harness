from pathlib import Path
import importlib.util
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
validator=module('validator',BASE/'payload/tools/harness/validate.py')
scanner=module('scanner',BASE/'payload/tools/harness/scan.py')
versioner=module("versioner",BASE/"payload/tools/harness/version.py")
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
        p=self.root/'docs/harness/registry.json'; p.parent.mkdir(parents=True,exist_ok=True)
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
        self.root.mkdir(); p=self.root/'docs/harness/registry.json'; p.parent.mkdir(parents=True)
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
        self.assertTrue((real/'repo/docs/harness/registry.json').is_file())
    def test_link_inside_target_refused(self):
        self.root.mkdir(); outside=Path(self.temp.name)/'outside'; outside.mkdir()
        self.link_or_skip(self.root/'docs',outside)
        with self.assertRaises(ValueError): installer.install(BASE/'payload',self.root,True)
        self.assertEqual([],list(outside.iterdir()))
    def test_skill_frontmatter(self):
        skills=list((BASE/'payload/.claude/skills').glob('*/SKILL.md'))
        self.assertEqual(19,len(skills))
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
    def test_scan_missing_and_unregistered_read_only(self):
        self.seed()
        (self.root/'docs/specs').mkdir(parents=True); (self.root/'docs/specs/record.md').write_text('moved',encoding='utf-8')
        (self.root/'record.md').unlink(); (self.root/'docs/new-spec.md').write_text('new',encoding='utf-8')
        before=snapshot(self.root)
        report=scanner.scan(self.root)
        self.assertEqual(before,snapshot(self.root))
        self.assertEqual(['docs/specs/record.md'],report['missing'][0]['candidates'])
        self.assertIn('docs/new-spec.md',report['unregistered'])
        self.assertNotIn('docs/harness/registry.json',report['unregistered'])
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
            text=(BASE/'payload/docs/harness'/name).read_text(encoding='utf-8')
            missing=[s for s in skills if '/'+s not in text]
            self.assertEqual([],missing,f'{name} does not mention {missing}')
    def test_update_replaces_untouched_keeps_changed(self):
        from unittest import mock
        installer.install(BASE/'payload',self.root,True)
        h=self.root/'docs/harness'
        old=b'old harness policy\n'
        (h/'POLICY.md').write_bytes(old)                      # an older, untouched harness version
        (h/'WORKFLOW.md').write_text('project edits\n',encoding='utf-8')  # changed by the project
        (h/'registry.json').write_text('{"project":"data"}',encoding='utf-8')
        (h/'GUIDE.en.md').write_bytes((BASE/'payload/docs/harness/GUIDE.en.md').read_bytes().replace(b'\n',b'\r\n'))  # CRLF copy
        (self.root/'.claude/skills/harness-bug/SKILL.md').unlink()
        with self.assertRaises(ValueError) as ctx: installer.install(BASE/'payload',self.root,True)
        self.assertIn('--update',str(ctx.exception))
        known={'docs/harness/POLICY.md':{installer.digest(old)}}
        with mock.patch.object(installer,'load_known',return_value=known):
            before=snapshot(self.root)
            installer.install(BASE/'payload',self.root,False,update=True)
            self.assertEqual(before,snapshot(self.root))       # preview writes nothing
            installer.install(BASE/'payload',self.root,True,update=True)
        current=lambda rel:(BASE/'payload'/rel).read_bytes()
        self.assertEqual(current('docs/harness/POLICY.md'),(h/'POLICY.md').read_bytes())
        self.assertEqual('project edits\n',(h/'WORKFLOW.md').read_text(encoding='utf-8'))
        self.assertEqual('{"project":"data"}',(h/'registry.json').read_text(encoding='utf-8'))
        self.assertIn(b'\r\n',(h/'GUIDE.en.md').read_bytes())  # same content, left alone
        self.assertTrue((self.root/'.claude/skills/harness-bug/SKILL.md').is_file())
        staging=next((self.root/'.harness-update').iterdir())
        self.assertEqual(old,(staging/'backup/docs/harness/POLICY.md').read_bytes())
        self.assertEqual(current('docs/harness/WORKFLOW.md'),(staging/'new/docs/harness/WORKFLOW.md').read_bytes())
        self.assertIn('docs/harness/WORKFLOW.md',(staging/'README.md').read_text(encoding='utf-8'))
        self.assertFalse((staging/'new/docs/harness/registry.json').exists())
        with mock.patch.object(installer,'load_known',return_value=known):
            self.assertEqual(0,installer.install(BASE/'payload',self.root,True,update=True))
        self.assertEqual(1,len(list((self.root/'.harness-update').iterdir())))  # nothing staged twice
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
        self.assertTrue((self.root/'tools/harness/validate.py').is_file())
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
        self.assertFalse((self.root/'.harness-update').exists())  # transformed files are known, nothing staged
        with self.assertRaises(ValueError): installer.antigravity_agent('---\nname: x\ntools: Read, Teleport\n---\nbody\n')
    def test_any_agent_install(self):
        installer.install(BASE/'payload',self.root,True,'any','project')
        self.assertTrue((self.root/'.agents/skills/harness-workflow/SKILL.md').is_file())
        self.assertTrue((self.root/'docs/harness/AGENTS-COMPAT.md').is_file())
        self.assertFalse((self.root/'.claude').exists()); self.assertFalse((self.root/'.agents/agents').exists())
        for p in (self.root/'.agents').rglob('SKILL.md'): self.assertNotIn('.claude/skills/',p.read_text(encoding='utf-8'))
        installer.install(BASE/'payload',self.root,True,'any','project',update=True)
        self.assertFalse((self.root/'.harness-update').exists())
        installer.install(BASE/'payload',self.root/'home',True,'any','user')
        self.assertTrue((self.root/'home/skills/harness-grill/SKILL.md').is_file())
        with self.assertRaisesRegex(ValueError,'"any"'): installer.install(BASE/'payload',self.root,False,'cursor','project')
    def test_skills_follow_the_open_format(self):
        for p in (BASE/'payload/.claude/skills').glob('*/SKILL.md'):
            head=p.read_text(encoding='utf-8').split('---')[1]
            fields=dict(l.split(': ',1) for l in head.strip().splitlines())
            self.assertEqual(p.parent.name,fields['name']); self.assertRegex(fields['name'],r'^[a-z0-9]+(-[a-z0-9]+)*$')
            self.assertLessEqual(len(fields['name']),64); self.assertTrue(0<len(fields['description'])<=1024)
        self.assertLess((BASE/'payload/docs/harness/CLAUDE.fragment.md').stat().st_size,8192)
    def test_antigravity_user_scope(self):
        home=self.root/'.gemini/config'
        installer.install(BASE/'payload',home,True,'antigravity','user')
        self.assertEqual(sorted(installer.PORTABLE_SKILLS),sorted(p.name for p in (home/'skills').iterdir()))
        self.assertEqual('.gemini/config',installer.USER_HOME['antigravity'])
    def test_antigravity_hooks_template(self):
        data=json.loads((BASE/'payload/docs/harness/hooks.antigravity.json').read_text(encoding='utf-8'))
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
        hooks_mod=module('hooks_p',BASE/'payload/tools/harness/hooks.py')
        settings=json.loads((BASE/'payload/docs/harness/settings.harness.json').read_text(encoding='utf-8'))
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
        self.assertTrue((BASE/'payload/docs/harness/templates/plan-review.md').is_file())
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
            self.assertIn(major_minor,(BASE/'payload/docs/harness'/guide).read_text(encoding='utf-8').splitlines()[1])
        self.assertEqual(version,json.loads((BASE/'package.json').read_text(encoding='utf-8'))['version'])
        self.assertEqual(version,(BASE/'payload/docs/harness/HARNESS-VERSION').read_text(encoding='utf-8').strip())
    def checks(self,*checks):
        p=self.root/'docs/harness/checks.json'; p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(json.dumps({'checks':list(checks)}),encoding='utf-8')
    def check_cli(self,*args,stdin=''):
        return subprocess.run([sys.executable,str(BASE/'payload/tools/harness/check.py'),'--root',str(self.root),*args],
                              input=stdin,capture_output=True,text=True,timeout=120)
    def py_check(self,name,code,**kw):
        return dict(name=name,command=[sys.executable,'-c',code],**kw)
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
        self.assertEqual(0,json.loads((self.root/'.harness/check-state.json').read_text(encoding='utf-8'))['failures'])
    def lessons(self,*rows,old=True):
        p=self.root/'docs/harness/LESSONS.md'; p.parent.mkdir(parents=True,exist_ok=True)
        head=(BASE/'payload/docs/harness/LESSONS.md').read_text(encoding='utf-8')
        if old:  # the 1.9 header without Status and Seen
            head=head.replace(' Status | Seen |','').replace('|---|---|---|---|---|---|---|---|---|','|---|---|---|---|---|---|---|')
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
        self.checks(); p=self.root/'docs/harness/checks.json'
        p.write_text(json.dumps({'checks':[],'guard':{'exempt':'tests/**'}}),encoding='utf-8')
        self.assertTrue(any('guard.exempt' in e for e in validator.validate(self.root)[0]))
    def test_lessons_status_and_seen(self):
        self.seed()
        self.lessons('| L-001 | 2026-12-12 | w | r | src/** | check | BUG-001 | rule | 2 |',
                     '| L-002 | 2026-12-12 | w | r | all | none | session | hint | 1 |',old=False)
        self.assertEqual([],validator.validate(self.root)[0])
        self.lessons('| L-001 | d | w | r | s | check | x | maybe | 0 |','| L-002 | d | w | r | s | check | x |',old=False)
        errors=' '.join(validator.validate(self.root)[0])
        for text in ('Status must be','Seen must be','mixed table'): self.assertIn(text,errors)
    def test_starter_files_are_valid(self):
        installer.install(BASE/'payload',self.root,True)
        self.assertEqual([],validator.validate(self.root)[0])
        settings=json.loads((BASE/'payload/docs/harness/settings.harness.json').read_text(encoding='utf-8'))
        self.assertTrue({'allow','ask','deny'}<=set(settings['permissions']))
        self.assertIn('Bash(git push --force *)',settings['permissions']['deny'])
        hook=settings['hooks']['Stop'][0]['hooks'][0]
        self.assertEqual('command',hook['type']); self.assertIn('--hook',hook['args'])
        hooks=settings['hooks']
        self.assertEqual(['Edit|Write|MultiEdit|NotebookEdit','Bash|PowerShell'],[e['matcher'] for e in hooks['PreToolUse']])
        for event,word,timeout in (('PreToolUse','guard',10),('SessionStart','session-start',15),('PreCompact','precompact',15)):
            for entry in hooks[event]:
                h=entry['hooks'][0]; self.assertEqual(word,h['args'][1]); self.assertEqual(timeout,h['timeout'])
        self.assertIn('Edit(/tools/harness/**)',settings['permissions']['ask'])
        self.assertIn('Bash(git commit *--no-verify*)',settings['permissions']['deny'])
        self.assertTrue({'docs/harness/LESSONS.md','docs/harness/checks.json'}<=installer.PROJECT_DATA)
    def test_evals_summary(self):
        folder=self.root/'docs/harness/evals'; folder.mkdir(parents=True)
        for i,(v,s,r) in enumerate([('1.8.0','A','fail'),('1.9.0','A','pass'),('1.9.0','B','partial'),('1.9.0','B','pass')]):
            (folder/f'EVAL-{i}.md').write_text(f'# Eval run\n- harness: {v}\n- scenario: {s}\n- result: {r}\n',encoding='utf-8')
        (folder/'EVAL-bad.md').write_text('- harness: 1.9.0\n- result: maybe\n',encoding='utf-8')
        evals=module('evals',BASE/'payload/tools/harness/evals.py')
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

HOOKS=BASE/'payload/tools/harness/hooks.py'
hooks=module('hooks',HOOKS)

class HookTests(unittest.TestCase):
    """tools/harness/hooks.py and validate.py --audit."""
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()/'proj'; self.root.mkdir()
    def env(self,**extra):
        env={k:v for k,v in os.environ.items() if k not in ('PYTHONIOENCODING','HARNESS_HOOKS','CLAUDE_PROJECT_DIR')}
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
        for path in ('README.md','docs/harness/x.py','tests/helpers.py','src/tests/x.py','src/a.test.ts','dist/app.js'):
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
        state=json.loads((self.root/'.harness/guard-state.json').read_text(encoding='utf-8'))
        self.assertIn('_nosession',state['sessions'])
    def test_gate_profiles_and_failure_handling(self):
        self.assertEqual(0,self.edit('a.py',HARNESS_HOOKS='off').returncode)
        self.assertEqual(0,self.bash('git commit --no-verify',HARNESS_HOOKS='off').returncode)
        (self.root/'docs/harness').mkdir(parents=True)
        (self.root/'docs/harness/checks.json').write_text(json.dumps({'checks':[],'guard':{'exempt':['**']}}),encoding='utf-8')
        self.assertEqual(0,self.edit('src/deep/a.py').returncode)
        self.assertEqual(2,self.bash('git commit --no-verify').returncode)
        (self.root/'docs/harness/checks.json').unlink()
        (self.root/'.harness').mkdir(exist_ok=True); (self.root/'.harness/guard-state.json').write_text('{not json',encoding='utf-8')
        self.assertEqual(2,self.edit('a.py').returncode)  # a corrupt state starts fresh, no crash
        (self.root/'.harness/guard-state.lock').write_text('',encoding='utf-8')  # held by another process
        self.assertEqual(0,self.edit('b.py').returncode)  # cannot record: fail open
        (self.root/'.harness/guard-state.lock').unlink()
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
        self.assertEqual(0,self.bash('python tools/harness/hooks.py ack src/a.py src\\b.py').returncode)
        self.assertEqual(0,self.edit('src/a.py').returncode)
        self.assertEqual(0,self.edit('src/b.py').returncode)
        self.assertEqual(2,self.edit('src/a.py',sid='s2').returncode)
        self.bash('py tools/harness/hooks.py ack pkg "src/*.py" ../out.py src/c.py')
        self.assertEqual(0,self.edit('src/c.py').returncode)
        self.assertEqual(2,self.edit('pkg/x.py').returncode)
        cli=subprocess.run([sys.executable,str(HOOKS),'ack','pkg','src/*.py','../out.py','src/d.py'],capture_output=True,
                           text=True,encoding='utf-8',env=self.env(),cwd=self.root,timeout=60)
        self.assertEqual(1,cli.returncode)
        for text in ('acknowledged: src/d.py','a folder','glob characters','outside the project'): self.assertIn(text,cli.stdout)
        self.assertEqual(['x.py','src\\b.py'],hooks.ack_args('py tools\\harness\\hooks.py ack x.py "src\\b.py"'))
        self.assertEqual(['x.py'],hooks.ack_args('python3 ./tools/harness/hooks.py ack x.py'))
        self.assertEqual([],hooks.ack_args('echo "python tools/harness/hooks.py ack x.py"'))
    def test_concurrent_acks_both_survive(self):
        event=lambda f,s: json.dumps({'session_id':s,'tool_name':'Bash','tool_input':{'command':f'python tools/harness/hooks.py ack {f}'}})
        procs=[subprocess.Popen([sys.executable,str(HOOKS),'guard'],stdin=subprocess.PIPE,env=self.env()) for _ in range(2)]
        for proc,f in zip(procs,('one.py','two.py')):  # feed both before waiting, so they race for the lock
            proc.stdin.write(event(f,'s1').encode()); proc.stdin.close()
        for proc in procs: self.assertEqual(0,proc.wait(timeout=60))
        keys=json.loads((self.root/'.harness/guard-state.json').read_text(encoding='utf-8'))['sessions']['s1']['keys']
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
        p=self.root/'docs/harness/registry.json'; p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(json.dumps({'schema_version':1,'artifacts':list(records)}),encoding='utf-8')
    def test_session_start_and_precompact(self):
        empty=self.run_hook('session-start',{'session_id':'s1','source':'startup'})
        context=json.loads(empty.stdout.decode('utf-8'))['hookSpecificOutput']['additionalContext']
        self.assertIn('no session record',context)
        for ident,action in (('SES-001','old step'),('SES-002','شغّل الاختبارات بعد تعديل src')):
            self.write(f'docs/{ident}.md',f'# Session\n\n## Next exact action and required context\n{action}\n')
        self.registry(*[dict(id=i,kind='session',path=f'docs/{i}.md',status='recorded',owner='t',updated='2026-12-12',links=[])
                        for i in ('SES-001','SES-002')])
        self.write('docs/harness/runs/DOC-001/run.md','# Run\n## Resume\nreview stage next\n')
        (self.root/'.harness').mkdir(exist_ok=True); (self.root/'.harness/check-state.json').write_text('{"failures": 2}',encoding='utf-8')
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
        head=(BASE/'payload/docs/harness/LESSONS.md').read_text(encoding='utf-8')
        self.write('docs/harness/LESSONS.md',head+'| L-001 | d | w | Run tests after src edits | src/** | check | B | rule | 1 |\n'
                   '| L-002 | d | w | Hint only | src/** | none | B | hint | 1 |\n'
                   '| L-003 | d | w | Not matched | lib/** | none | B | rule | 1 |\n'
                   '| L-004 | d | w | Old rule | src/** | none | B | superseded | 1 |\n')
        context=json.loads(self.run_hook('session-start',{'session_id':'s1'}).stdout.decode('utf-8'))['hookSpecificOutput']['additionalContext']
        self.assertIn('L-001',context)
        for ident in ('L-002','L-003','L-004'): self.assertNotIn(ident,context)
        self.assertTrue(hooks.glob_match('src/**','src/deep/x.py'))
    def audit(self,*args):
        home=Path(self.temp.name)/'home'; home.mkdir(exist_ok=True)
        return subprocess.run([sys.executable,str(BASE/'payload/tools/harness/validate.py'),'--root',str(self.root),'--audit',
                               '--home',str(home),*args],capture_output=True,text=True,encoding='utf-8',timeout=60)
    def settings(self,name,data):
        p=self.root/'.claude'/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(data),encoding='utf-8')
    def test_audit(self):
        r=self.audit()
        self.assertEqual(0,r.returncode); self.assertIn('MISS PreToolUse hook',r.stdout); self.assertIn('Top actions',r.stdout)
        harness=json.loads((BASE/'payload/docs/harness/settings.harness.json').read_text(encoding='utf-8'))
        harness['hooks']['PostToolUse']=[{'hooks':[{'type':'command','command':'lint-runner'}]}]
        self.settings('settings.json',harness)
        self.write('docs/harness/checks.json',json.dumps({'checks':[{'name':'t','command':'x'}]}))
        self.registry(dict(id='SES-001',kind='session',path='x.md',status='recorded',owner='t',updated='2026-12-12',links=[]))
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
        code,out=self.agy('guard','run_command',{'CommandLine':'python tools/harness/hooks.py ack src/c.py'})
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
        check=BASE/'payload/tools/harness/check.py'
        p=self.root/'docs/harness/checks.json'; p.parent.mkdir(parents=True)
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
        return subprocess.run([sys.executable,str(BASE/'payload/tools/harness/check.py'),'--hook'],input=b'{}',
                              capture_output=True,env=self.env(**env),timeout=60).returncode
    def test_stop_hook_sees_every_change(self):
        self.git_init()
        def git(*args):
            subprocess.run(['git','-C',str(self.root),'-c','user.name=t','-c','user.email=t@example.com',*args],check=True,capture_output=True)
        # The check fails when any code file contains BAD, and counts its runs in the ignored .harness folder.
        self.write('.gitignore','.harness/\n')
        self.write('docs/harness/checks.json',json.dumps({'checks':[{'name':'c','command':[sys.executable,'check_me.py']}]}))
        self.write('check_me.py',"import pathlib,sys\nopen('.harness/runs','a').write('x')\n"
                   "sys.exit(any('BAD' in p.read_text(encoding='utf-8') for p in pathlib.Path('src').rglob('*.py')))\n")
        runs=lambda: len((self.root/'.harness/runs').read_text())
        self.write('src/a.py','ok\n'); self.write('.harness/x','')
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
        self.write('docs/harness/checks.json',json.dumps({'checks':[{'name':'bad','command':[sys.executable,'-c','raise SystemExit(1)']}]}))
        self.assertEqual(2,self.stop_hook())
        self.assertEqual(0,self.stop_hook(HARNESS_HOOKS='off'))
        r=subprocess.run([sys.executable,str(BASE/'payload/tools/harness/check.py'),'--on','stop'],capture_output=True,
                         env=self.env(HARNESS_HOOKS='off'),timeout=60)
        self.assertEqual(2,r.returncode)  # pre-commit and CI still check
    def test_audit_antigravity(self):
        (self.root/'.agents').mkdir()
        hooks_json=json.loads((BASE/'payload/docs/harness/hooks.antigravity.json').read_text(encoding='utf-8'))
        hooks_json['other-linter']={'PostToolUse':[{'matcher':'edit_file','hooks':[{'type':'command','command':'lint-runner x'}]}]}
        (self.root/'.agents/hooks.json').write_text(json.dumps(hooks_json),encoding='utf-8')
        self.write('.agents/skills/harness-workflow/SKILL.md','x')
        self.write('AGENTS.md','Read docs/harness/POLICY.md first.\n')
        self.write('docs/harness/checks.json',json.dumps({'checks':[{'name':'t','command':'x'}]}))
        self.registry(dict(id='SES-001',kind='session',path='x.md',status='recorded',owner='t',updated='2026-12-12',links=[]))
        r=self.audit('--json'); report=json.loads(r.stdout)
        self.assertEqual(0,r.returncode,r.stderr); self.assertEqual('antigravity',report['tool'])
        self.assertTrue(all(p['ok'] for p in report['presence']),report['presence'])
        self.assertIn('lint-runner',' '.join(report['other_hooks']))
        hooks_json['harness-guard']['enabled']=False
        (self.root/'.agents/hooks.json').write_text(json.dumps(hooks_json),encoding='utf-8')
        secret='ghp_'+'Q'*36
        self.write('AGENTS.md',f'Read docs/harness/POLICY.md first.\ntoken: {secret}\n')
        r=self.audit()
        self.assertEqual(1,r.returncode); self.assertIn('MISS PreToolUse hook',r.stdout); self.assertIn('AGENTS.md:2',r.stdout)
        self.assertNotIn('QQQQQQQQ',r.stdout+r.stderr)
    def test_pre_commit_template(self):
        self.git_init()
        shutil.copytree(BASE/'payload/tools',self.root/'tools',ignore=shutil.ignore_patterns('__pycache__'))
        hook=self.root/'.git/hooks/pre-commit'; hook.parent.mkdir(exist_ok=True)
        shutil.copy(BASE/'payload/docs/harness/templates/pre-commit',hook); hook.chmod(0o755)
        self.write('check_me.py',"import os,sys,subprocess,tempfile\n"
                   "d=tempfile.mkdtemp(); subprocess.run(['git','init','-q',d],check=True)\n"
                   "top=subprocess.run(['git','-C',d,'rev-parse','--absolute-git-dir'],capture_output=True,text=True).stdout\n"
                   "sys.exit(os.path.exists('BAD') or os.path.basename(d) not in top)\n")
        self.write('docs/harness/checks.json',json.dumps({'checks':[{'name':'own','command':[sys.executable,'check_me.py']}]}))
        def commit():
            subprocess.run(['git','-C',str(self.root),'add','-A'],check=True,capture_output=True)
            return subprocess.run(['git','-C',str(self.root),'-c','user.name=t','-c','user.email=t@example.com','commit','-m','x'],
                                  capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=120)
        self.write('BAD'); r=commit()
        self.assertNotEqual(0,r.returncode); self.assertIn('FAIL own',r.stdout+r.stderr)
        (self.root/'BAD').unlink(); r=commit()
        self.assertEqual(0,r.returncode,r.stdout+r.stderr)
    def test_hooks_record_when_they_ran(self):
        self.write('docs/harness/checks.json','{"checks": []}')
        settings=json.loads((BASE/'payload/docs/harness/settings.harness.json').read_text(encoding='utf-8'))
        self.settings('settings.json',settings)
        self.assertIn('never ran',self.audit().stdout)
        self.bash('git status'); self.run_hook('session-start',{'session_id':'s1'})
        subprocess.run([sys.executable,str(BASE/'payload/tools/harness/check.py'),'--hook'],input=b'{}',env=self.env(),timeout=60)
        seen={p['check'].split()[0]:p.get('seen') for p in json.loads(self.audit('--json').stdout)['presence']}
        self.assertTrue(seen['PreToolUse'] and seen['SessionStart'] and seen['Stop']); self.assertIsNone(seen['PreCompact'])
        (self.root/'.harness/hooks-seen.json').unlink(); (self.root/'.harness/hooks-seen.json').mkdir()
        self.assertEqual(2,self.bash('git commit --no-verify').returncode)  # a failed record changes nothing
        self.assertEqual([],list((self.root/'.harness').glob('hooks-seen*.tmp')))
    def test_probe_keeps_no_values(self):
        r=self.run_hook('probe',{'hook_event_name':'preToolUse','toolName':'edit','cwd':str(self.root),
                                 'toolArgs':{'path':'src/private.py','env':['ghp_'+'Z'*36],'count':3}})
        self.assertEqual((0,b''),(r.returncode,r.stdout))
        line=(self.root/'.harness/probe.jsonl').read_text(encoding='utf-8'); row=json.loads(line)
        self.assertEqual(('preToolUse','edit'),(row['event'],row['tool']))
        self.assertEqual({'path':'str','env':['str'],'count':'int'},row['input']['toolArgs'])
        for value in ('private','ZZZ',self.root.name+'/'): self.assertNotIn(value,line)
    def test_audit_any_agent(self):
        self.git_init(); self.write('.agents/skills/harness-workflow/SKILL.md','x')
        report=json.loads(self.audit('--json').stdout)
        self.assertEqual('any',report['tool'])
        self.assertEqual(['skills in .agents/skills'],[p['check'] for p in report['presence'] if p['ok']])
        self.write('AGENTS.md','Read docs/harness/POLICY.md\n')
        self.write('docs/harness/checks.json',json.dumps({'checks':[{'name':'t','command':'x'}]}))
        self.registry(dict(id='SES-001',kind='session',path='x.md',status='recorded',owner='t',updated='2026-12-12',links=[]))
        templates=BASE/'payload/docs/harness/templates'
        self.write('.git/hooks/pre-commit',(templates/'pre-commit').read_text(encoding='utf-8'))
        self.write('.github/workflows/harness.yml',(templates/'harness-ci.yml').read_text(encoding='utf-8'))
        report=json.loads(self.audit('--json').stdout)
        self.assertTrue(all(p['ok'] for p in report['presence']),report['presence']); self.assertEqual([],report['actions'])
    def test_check_ignores_guard_key(self):
        p=self.root/'docs/harness/checks.json'; p.parent.mkdir(parents=True)
        p.write_text(json.dumps({'checks':[{'name':'ok','command':[sys.executable,'-c','print(1)']}],'guard':{'exempt':['**']}}),encoding='utf-8')
        r=subprocess.run([sys.executable,str(BASE/'payload/tools/harness/check.py'),'--root',str(self.root)],capture_output=True,text=True,timeout=60)
        self.assertEqual(0,r.returncode,r.stderr); self.assertIn('PASS ok',r.stdout)

if __name__=='__main__': unittest.main()
