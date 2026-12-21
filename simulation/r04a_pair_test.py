import unittest
import numpy as np
from r04a_pair import PAIRS, Direct, Workspace
from r03e_boxes import config, layout, initial, ROOT, verify
from r03re_window import bind

class Matched(unittest.TestCase):
    def test_pairs(self):
        for a,b in [('R04S101','R04S102'),('R04S103','R04S104')]:
            k,label,_=PAIRS[a]
            self.assertEqual(PAIRS[b][:2],(k,label))
            self.assertEqual({PAIRS[i][2] for i in (a,b)},{Workspace,Direct})
            self.assertEqual(layout(k)['objects'][0][3],label.split()[0])
            cfg=config(k,paced=True)
            verify(cfg,ROOT/'states.npy',0,True,375)
            bind(cfg,k,True,True,0,True,375,True,False,False)
            row=np.load(ROOT/'states.npy',allow_pickle=False)[0]
            self.assertFalse(np.array_equal(initial(k,row),initial('R04A' if k=='R04C' else 'R04B',row)))
            self.assertRaises(ValueError,bind,cfg,k,True,True,0,True,375,True,True,False)
    def test_tools(self):
        def offered(cls):
            s=object.__new__(cls)
            s.variant='conditional'
            s.readonly=False
            return {t['function']['name']:t for t in s.model_tools}
        full=offered(Workspace)
        full.pop('workspace')
        self.assertEqual(full,offered(Direct))
        self.assertTrue({'move','gripper','follow_plan','experience'}<=set(full))

class Signals(unittest.TestCase):
    def test_equal_visible_config(self):
        from r04a_pair import SIGNALS,body_for
        a,b=SIGNALS
        self.assertEqual(PAIRS[a],PAIRS[b])
        self.assertEqual(body_for(a).worker_flags,('--r04-same',))
        self.assertEqual(body_for(b).worker_flags,('--r04-cue',))
        self.assertRaises(KeyError,body_for,'R04S104')
