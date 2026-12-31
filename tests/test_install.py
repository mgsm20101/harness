from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import *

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
    def test_installed_tools_symmetric(self):
        self.root.mkdir()
        (self.root / '.claude/skills/harness-workflow').mkdir(parents=True)
        (self.root / '.claude/skills/harness-workflow/SKILL.md').write_text('x', encoding='utf-8')
        (self.root / '.agents/skills/harness-workflow').mkdir(parents=True)
        (self.root / '.agents/skills/harness-workflow/SKILL.md').write_text('x', encoding='utf-8')
        (self.root / '.agents/agents').mkdir(parents=True)
        (self.root / '.agents/agents/harness-critic.md').write_text('x', encoding='utf-8')
        self.assertEqual(['claude', 'antigravity'], installer.installed_tools(self.root, 'claude'))
        self.assertEqual(['antigravity', 'claude'], installer.installed_tools(self.root, 'antigravity'))
        self.assertEqual(['codex', 'antigravity', 'claude'], installer.installed_tools(self.root, 'codex'))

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
        self.assertEqual(21,len(skills))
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
        self.assertEqual([],validator.check_lessons(self.root))
        for source in ('CVE-2025-55182','CVE-2025-6514','GHSA-673q-mjm6-r5xr')*2:  # a source counts once
            record(source,'2026-12-31','--apply')
        self.assertIn('BUG-001, BUG-002, CVE-2025-55182, CVE-2025-6514, GHSA-673q-mjm6-r5xr | hint | 5 |',path.read_text())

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

