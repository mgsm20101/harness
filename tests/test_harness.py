from pathlib import Path
import importlib.util
import tempfile
import unittest
import json
import hashlib
import shutil
import subprocess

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
        self.assertEqual(17,len(skills))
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
    def test_codex_project_install(self):
        installer.install(BASE/'payload',self.root,True,'codex','project')
        self.assertTrue((self.root/'.agents/skills/harness-release/SKILL.md').is_file())
        self.assertTrue((self.root/'tools/harness/validate.py').is_file())
        self.assertFalse((self.root/'.claude').exists())
    def test_user_scope_installs_portable_skills_only(self):
        installer.install(BASE/'payload',self.root,True,'claude','user')
        self.assertEqual(sorted(installer.PORTABLE_SKILLS),sorted(p.name for p in (self.root/'skills').iterdir()))
        self.assertEqual(['skills'],[p.name for p in self.root.iterdir()])
    def test_project_scope_needs_target_and_known_options(self):
        with self.assertRaises(ValueError): installer.install(BASE/'payload',None,False,'claude','project')
        with self.assertRaises(ValueError): installer.install(BASE/'payload',self.root,False,'cursor','project')
        with self.assertRaises(ValueError): installer.install(BASE/'payload',self.root,False,'claude','global')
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

if __name__=='__main__': unittest.main()
