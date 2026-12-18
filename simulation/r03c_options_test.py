from types import SimpleNamespace
import unittest,json,numpy as np
from pathlib import Path
from r03c_options import options,Options
class Checks(unittest.TestCase):
    def test_same(self):
        p=Path('r03c_data')
        src=Path(json.loads((p/'inventory.json').read_bytes())['C18']['root'])
        old=json.loads((p/'routes.json').read_bytes())['C18']
        with np.load(src/'0.npz') as x:
            out=options(src/'actual.xml',x,old[0]['target'])
        self.assertEqual(len(out),6)
        for a,b in zip(out,old[1:]):
            self.assertEqual((a['via'],a['peak'],a['complete']),(b['via'],b['peak'],bool(b['end'])))
    def test_stale(self):
        s=SimpleNamespace(seen=set(),unknown=False,diagnostic=None,source='fixture',snapshot=None,
            log=SimpleNamespace(obs='',inflight=False,decide=lambda *a:None),plans={'p1':{}},
            current=lambda:dict(id='test'),check_binding=lambda *a:False,feedback=lambda cid,r:r)
        for i,a in enumerate([dict(ref='p1'),dict(ref=[]),dict(ref='p2')]):
            self.assertEqual(Options.actor(s,str(i),'route_options',a)['status'],'not_started')
