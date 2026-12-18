"""Actual program recovery, retained point and dispatch vs refusal."""
import unittest,json,gzip
from pathlib import Path
from r03d_program_audit import audit
from r02_pack import restore

class Dispatch(unittest.TestCase):
    def test_interruption(self):
        r=audit('D27')
        self.assertEqual([m['parents'] for m in r['moves']],[[],['workspace']])
        self.assertEqual(r['moves'][-1]['status'],'interrupted')
        self.assertEqual(r['programs'][0]['status'],'not_started')
    def test_recovery(self):
        d=Path('r03c_data/D28')
        restore(d,None)
        r=audit('D28')
        self.assertEqual([m['parents'] for m in r['moves']],[['workspace']]*2)
        self.assertEqual(r['programs'][-1]['children'],['move','read_body_state','observe'])
        events=list(map(json.loads,next(d.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
        records={x['call_id']:x['result'] for x in events if x['kind']=='receipt'}
        def tool(i):
            return json.loads((d/f'{i}.response').read_bytes())['choices'][0]['message']['tool_calls'][0]
        saved=records[tool(4)['id']]['output']['result']['data']['world_m']
        self.assertIn('saved["probe2"]',json.loads(tool(6)['function']['arguments'])['code'])
        sent=[x for x in events if x['kind']=='dispatch']
        self.assertEqual(sent[0]['cmd']['xyz'][:2],saved[:2])
        self.assertEqual([x['execution'] for x in sent],[m['execution'] for m in r['moves']])
        self.assertTrue(all(m['status']=='motion_completed' for m in r['moves']))
        with gzip.open(d/'a11.jsonl.gz') as f:
            self.assertFalse(any(x['error'] or x['fingers'] or any(1 not in pair[2:4] for pair in x['pairs']) for x in map(json.loads,f)))
