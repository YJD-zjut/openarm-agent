import json
import tempfile
import unittest
from pathlib import Path
from rua_r05.checkpoint import inspect_episode, read, sample_groups


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.events=[dict(kind='start',body='Panda.sim',id='r/1'),
                     dict(kind='observation',snapshot='s',operation=0,steps=1,id='r/2'),
                     dict(kind='end',id='r/3',locked=False,unknown=False)]
        self.worker=dict(op46=0,start=0,end=1,receipt=dict(execution='init',steps=1,
                         stop_confirmed=None),errors=[],error='',revision='v',width=2,
                         end46=dict(time=.01,eef=[0,0,0]))
        self.t=dict(key=['init','v'],terminal=True,time=.01,index=[1,3],
                    error=None,tcp=[0,0,.001])

    def inspect(self):
        return inspect_episode(self.events,[self.worker],[self.t])

    def test_distinct_sources(self):
        r=self.inspect()
        self.assertEqual(r['disposition'],'historical_only')
        self.assertEqual(r['segments'][0]['position_difference_mm'],1)

    def test_lock(self):
        self.events[-1]['locked']=True
        self.assertEqual(self.inspect()['disposition'],'isolated')

    def test_unknown_or_interrupted_log(self):
        self.events[-1]['unknown']=True
        with self.assertRaises(ValueError):self.inspect()
        self.events.pop()
        with self.assertRaises(ValueError):self.inspect()

    def test_identity(self):
        self.t['key'][0]='wrong'
        with self.assertRaises(ValueError):self.inspect()

    def test_dropped_sample(self):
        samples=[dict(key=['init','v'],index=[1,j],terminal=False) for j in (1,2)]+[self.t]
        self.assertEqual(len(list(sample_groups(samples,[self.worker]))),1)
        for bad in (samples[1:],samples[:-1],samples+samples):
            with self.assertRaises(ValueError):list(sample_groups(bad,[self.worker]))

    def test_crash_residue(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d,'a'*32+'.jsonl').write_text(json.dumps(self.events[0])+'\n{')
            r=read(d)
            self.assertEqual(r['disposition'],'unresolved')
            self.assertFalse(r['replay'] or r['live_body_verified'])
