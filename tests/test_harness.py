from pathlib import Path
import importlib.util
import tempfile
import unittest
import json
import hashlib

BASE=Path(__file__).resolve().parents[1]
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod
installer=module('installer',BASE/'tools/install.py')
validator=module('validator',BASE/'payload/tools/harness/validate.py')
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
        self.assertEqual(13,len(skills))
        for p in skills:
            text=p.read_text(encoding='utf-8'); front=text.split('---',2)[1]
            self.assertTrue(text.startswith('---\n'))
            self.assertIn('name: '+p.parent.name+'\n',front)
            self.assertIn('description: "Use when ',front)
            self.assertGreater(len(text.split('---',2)[2].strip()),100)

    def test_agents_return_contract(self):
        agents=sorted((BASE/'payload/.claude/agents').glob('*.md'))
        self.assertEqual(['harness-critic','harness-implementer','harness-planner','harness-reviewer'],[p.stem for p in agents])
        for p in agents:
            text=p.read_text(encoding='utf-8'); front=text.split('---',2)[1]
            self.assertIn('name: '+p.stem+'\n',front)
            self.assertIn('description: "Use when ',front)
            body=text.split('---',2)[2]
            for marker in ('HARNESS-RESULT','END-HARNESS-RESULT','result_file:','status:','next_action:','cannot start other subagents'):
                self.assertIn(marker,body,f'{p.name} lacks {marker}')
    def test_package_uses_lf(self):
        for p in BASE.rglob('*'):
            if p.is_file() and '.git' not in p.parts and '__pycache__' not in p.parts:
                self.assertNotIn(b'\r\n',p.read_bytes(),f'CRLF in {p.relative_to(BASE)}')

if __name__=='__main__': unittest.main()
