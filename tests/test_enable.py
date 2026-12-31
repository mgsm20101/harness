from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import *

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


