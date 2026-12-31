from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import *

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
        if not sh_works(): self.skipTest('sh cannot execute in this environment')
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

