"""Integration replay on untouched Panda receipts; no remote backend."""
import json,unittest
from pathlib import Path
from r03d_profile import join
from rua_perception.body_profile import panda_receipt

class Receipts(unittest.TestCase):
    def test_panda(self):
        seen=set()
        missing=[]
        for tag in ['D05','D10','D11','D12','D13']:
            folder=Path('r03c_data')/tag
            events,=folder.glob('?'*32+'.jsonl')
            trace=[json.loads(line) for line in (folder/'evaluation/trace.jsonl').read_bytes().splitlines()]
            rows=list(map(json.loads,events.read_bytes().splitlines()))
            for e in rows:
                if e['kind']!='receipt' or 'execution' not in e['result']:continue
                r=e['result']
                effect,=[x for x in rows if x['kind']=='effect' and x['execution']==r['execution']]
                out=join(r,effect)
                self.assertEqual(out['native_time'],'measured_time' in r)
                self.assertFalse(out['control_authority'])
                self.assertEqual(out['time_s'],trace[r['steps']-1]['state'][0])
                for bad in (dict(effect,execution='other'),dict(effect,sim_time=-1)):
                    with self.assertRaises(ValueError):join(r,bad)
                with self.assertRaises(ValueError):join(dict(r,status='unknown'),effect)
                if 'measured_time' not in r:
                    self.assertEqual(r['body']['time'],trace[r['steps']-1]['state'][0])
                    missing.append((tag,r['steps']))
                    continue
                x=panda_receipt(r)
                self.assertFalse(x['control_authority'])
                self.assertEqual(x['execution'],r['execution'])
                self.assertEqual(x['time_s'],trace[r['steps']-1]['state'][0])
                self.assertEqual(x['velocity_m_s'],r['body']['grip_site_velocity_world_m_s'])
                self.assertEqual(x['gripper']['contact_checks'],r['body']['contact_checks'])
                with self.assertRaises(ValueError):panda_receipt(dict(r,measured_time=-1))
                seen.add(x['execution'])
        self.assertEqual(len(seen),12)
        self.assertEqual(missing,[('D12',n) for n in (56,68,80,92)])

