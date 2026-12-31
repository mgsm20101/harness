from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import *

import test_hooks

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



class DamageHookTests(test_hooks.HookTests):
    """The whole hook: the same answer from Bash, PowerShell, lean-ctx and Antigravity."""
    hooks_mod = module('hooks_mod', BASE / 'payload/.claude/harness/tools/hooks.py')
    def answer(self,event,**env):
        r=self.run_hook('guard',event,**env)
        if r.returncode==2: return 'deny'
        self.assertEqual(0,r.returncode,r.stderr); out=json.loads(r.stdout) if r.stdout.strip() else {}
        return {'force_ask':'ask','deny':'deny',None:None}[out.get('decision')] or out.get('hookSpecificOutput',{}).get('permissionDecision')
    def answer_inproc(self,event,**env):
        from unittest import mock
        out_buf, err_buf = io.StringIO(), io.StringIO()
        new_env = self.env(**env)  # CLAUDE_PROJECT_DIR must be the test project, also inside a Claude Code session
        with mock.patch.dict(os.environ, new_env, clear=True), \
             mock.patch.object(sys, 'stdin', io.StringIO(json.dumps(event))), \
             mock.patch.object(sys, 'stdout', out_buf), \
             mock.patch.object(sys, 'stderr', err_buf):
            rc = self.hooks_mod.main(['guard'])
        if rc == 2: return 'deny'
        self.assertEqual(0, rc, err_buf.getvalue())
        raw = out_buf.getvalue().strip()
        out = json.loads(raw) if raw else {}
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
                    with self.subTest(shell=shell,command=command): self.assertEqual(level,self.answer_inproc({'session_id':'s','cwd':str(self.root),**event}))
        # Subprocess smoke test: 1 representative command per shell format
        for shell, event in (('Bash', {'tool_name':'Bash','tool_input':{'command':'rm -rf .git'}}),
                             ('PowerShell', {'tool_name':'PowerShell','tool_input':{'command':'rm -rf .git'}}),
                             ('ctx_shell', {'tool_name':'mcp__lean-ctx__ctx_shell','tool_input':{'command':'rm -rf .git','cwd':str(self.root)}}),
                             ('Antigravity', {'toolCall':{'name':'run_command','args':{'CommandLine':'rm -rf .git'}},'workspacePaths':[str(self.root)]})):
            with self.subTest(subprocess_shell=shell): self.assertEqual('deny', self.answer({'session_id':'s','cwd':str(self.root),**event}))
        self.assertTrue((self.root/'src/a.py').is_file())
        self.assertIsNone(self.answer_inproc({'tool_name':'Bash','tool_input':{'command':'rm -rf /'}},HARNESS_HOOKS='off'))
    def test_drastic_rewrite_is_asked(self):
        text=''.join(f'line {i}\n' for i in range(100)); self.write('notes.md',text); self.write('docs/STATUS.md',text)
        def write(path,content,tool='Write',**data): return self.answer({'tool_name':tool,'tool_input':{'file_path':str(self.root/path),**({'content':content} if tool=='Write' else data)}})
        self.assertEqual('ask',write('notes.md','new\n')); self.assertIsNone(write('notes.md',text+'more\n')); self.assertIsNone(write('docs/STATUS.md','new\n'))
        self.assertEqual('ask',write('notes.md','',tool='Edit',old_string=text[:600],new_string=''))
        self.assertIsNone(write('notes.md','',tool='Edit',old_string='line 5\n',new_string='x\n'))
        self.assertIn('removes 100 of the 100 lines',self.run_hook('guard',{'tool_name':'Write','tool_input':{'file_path':str(self.root/'notes.md'),'content':'new'}}).stdout.decode('utf-8'))
# inherited tests already run in HookTests
for _name in [n for n in dir(test_hooks.HookTests) if n.startswith('test_')]: setattr(DamageHookTests,_name,None)
del _name
