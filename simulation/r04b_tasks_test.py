import unittest,gzip,json
from r03g2_test import fake
from r04b_tasks import CASES,Tasks,Direct,GOALS,root,partial
from r04b_tasks_score import motion
from r03e_boxes import layout
from r03c import program
from time import monotonic

class Check(unittest.TestCase):
    def test_layout(self):
        for key in GOALS:
            pair=[c for c in CASES.values() if c[-1]==key]
            self.assertEqual({c[2] for c in pair},{Direct,Tasks})
            self.assertEqual(pair[0][:2],pair[1][:2])
            scene,label=pair[0][:2]
            cfg=layout(scene)
            self.assertEqual(cfg['objects'][0][3],label.split()[0])
            self.assertNotEqual(cfg['objects'][1][3],cfg['objects'][0][3])
            self.assertEqual('cube' in label,len(set(cfg['shapes09'][0][1]))==1)
        self.assertEqual(layout('E02')['objects'][0][3],'blue')

    def test_exposure(self):
        def tools(cls):
            s=fake()
            s.__class__=cls
            s.records=[]
            return {t['function']['name']:t for t in s.model_tools}
        both=tools(Tasks)
        both.pop('workspace')
        self.assertEqual(both,tools(Direct))

    def test_partial_replay_inputs(self):
        class CheckOnly:
            unknown=False
            def actor(self,cid,tool,args):
                calls=[]
                def invoke(name,kw):
                    calls.append(name)
                    return dict(status='partial' if name=='move' else 'read')
                program(args['code'],{},invoke,monotonic()+3)
                assert calls==['read_body_state','move']
                raise StopIteration
        self.assertRaises(StopIteration,partial,CheckOnly(),'R04S230')

    def test_evidence(self):
        with gzip.open(root/'R04S201'/'a11.jsonl.gz') as f:rows=list(map(json.loads,f))
        self.assertIsNone(motion(rows[:next(i for i,x in enumerate(rows) if x['terminal'])+1])['first_high_time_s'])
        actual=motion(rows)
        self.assertGreater(actual['max_free_opposed_rise_m'],.03)
        self.assertIsNone(actual['table_no_finger_s'])

    def test_interruption(self):
        from r03g_ledger import audit
        from unittest.mock import patch
        from pathlib import Path
        tag='R04S231'
        if not (root/tag/'31.response').exists():self.skipTest('needs S231')
        a=audit(tag,False)
        self.assertEqual((a['wires'],a['responses'],a['requests'],a['missing_usage']),(31,31,30,1))
        self.assertNotIn('missing_usage',audit('R04S201',False))
        original=Path.read_bytes
        def wrong(path):
            raw=original(path)
            if path.name==tag+'.json':
                data=json.loads(raw)
                data['errors']=[]
                return json.dumps(data).encode()
            return raw
        with patch.object(Path,'read_bytes',wrong):
            self.assertRaises(AssertionError,audit,tag,False)
