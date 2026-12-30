"""Parsing only. No access to dispatch or any model service."""
import json
import unittest
from types import SimpleNamespace
from pathlib import Path
from rua_r05.sensors import SensorSession
from rua_r05.test_pure_read_batches import choice
from rua_r07cm.gallery import HistoryGallery
from rua_r07cm.provenance import SensorProvenance
from rua_r07c.read_join import ReadJoin


class Candidate(ReadJoin, SensorProvenance, HistoryGallery, SensorSession):
    pass


def session():
    s = object.__new__(Candidate)
    s.log = SimpleNamespace(inflight=False)
    s.diagnostic = s.unknown = s.readonly = False
    s.seen = set()
    s.memory_path = 'fixture'
    return s


class ReadTest(unittest.TestCase):
    def test_block(self):
        def rejected(s, request):
            rows=s.parse_calls(request, None, spatial=True)
            self.assertTrue(all(k=='invalid_batch' for _, k, _ in rows))
        for name in ('observe','move','execute_plan','gripper','save_asset',
                     'remember_experience','preview_move','lower_until_support'):
            rejected(session(),choice(('sensor_history',{}),(name,{})))
        q=choice(('sensor_history',{}),('query_memory',{}))
        for field in ('unknown','diagnostic','readonly','seen','inflight','memory_path'):
            s=session()
            setattr(s.log if field=='inflight' else s,field,
                    {'memory_path':None,'seen':{'0'}}.get(field,True))
            rejected(s,q)
        rejected(session(),choice(('sensor_history',{}),('read_body_state',{'bad':1})))
        q['message']['tool_calls'][1]['id']='0'
        with self.assertRaises(ValueError):
            session().parse_calls(q,None,spatial=True)

    def test_actual(self):
        total=opened=0
        for i in range(221,225):
            folder=Path(__file__).parent/'results'/f'R07S{i}'
            root=Path('runs')/json.loads((folder/'session_cost.json').read_bytes())['run']
            data=json.loads((folder/'read_cost.json').read_bytes())
            for t,v in data['rejects'].items():
                q=json.loads((root/f'{t}.response').read_bytes())['choices'][0]
                s=session()
                before=super(ReadJoin,s).parse_calls(q,None,spatial=True)
                self.assertTrue(all(n=='invalid_batch' for _,n,_ in before))
                after=s.parse_calls(q,None,spatial=True)
                total+=1
                if int(t) in data['archive_text_candidates']:
                    self.assertEqual(after,[(c['id'],c['function']['name'],
                        json.loads(c['function']['arguments'])) for c in q['message']['tool_calls']])
                    opened+=1
                else:
                    self.assertEqual(before,after)
        self.assertEqual((total,opened),(20,14))
