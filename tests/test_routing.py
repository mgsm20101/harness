from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import *

class RoutingTests(unittest.TestCase):
    """The words users say are in the descriptions, and the routing sentences stay a usable set."""
    def test_cases_file(self):
        cases=json.loads((BASE/'tests/routing-cases.json').read_text(encoding='utf-8'))['cases']
        self.assertGreaterEqual(len(cases),40); self.assertEqual(len(cases),len({c['say'] for c in cases}))
        self.assertLessEqual({r for c in cases for r in c['route']},{'workflow','staged','later','bug','small-edit','status','question','plan','review','security','ui','release','handover','ask'})
    def test_descriptions_have_arabic_words(self):
        arabic=[p.parent.name for p in (BASE/'payload/.claude/skills').glob('*/SKILL.md') if re.search('[؀-ۿ]',p.read_text(encoding='utf-8').split('---',2)[1])]
        self.assertGreaterEqual(len(arabic),17)
