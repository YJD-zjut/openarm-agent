import json,unittest,copy
from pathlib import Path
from harness01.context import compact
from harness01.provider02 import validate

class Test(unittest.TestCase):
    def test_compact(self):
        d=dict(messages=[dict(role='assistant',reasoning_content='test',tool_calls=[{'id':'a'}]),
                         dict(role='tool',content='evidence'),dict(role='user',content='constraint')])
        before=copy.deepcopy(d)
        out=compact(d)
        self.assertEqual(d,before)
        self.assertEqual(out['messages'][1:],d['messages'][1:])
        self.assertEqual(out['messages'][0],dict(role='assistant',tool_calls=[{'id':'a'}]))
        self.assertEqual(compact(out),out)
    def test_contract(self):
        records=[json.loads(line) for p in Path('runs').glob('*/*.jsonl') if p.stem==p.parent.name
                 for line in p.read_text().splitlines() if '"kind": "provider"' in line]
        self.assertTrue(records)
        for row in records:validate(row)
        r=next(x for x in records if x['regions'])
        for patch in [dict(state='empty'),dict(schema='other'),dict(regions=r['regions']*2),dict(bgr='')]:
            with self.assertRaises(ValueError):validate(dict(r,**patch))
if __name__=='__main__':unittest.main()
