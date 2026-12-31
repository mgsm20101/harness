from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import *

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
        if not sh_works(): self.skipTest('sh cannot execute in this environment')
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

