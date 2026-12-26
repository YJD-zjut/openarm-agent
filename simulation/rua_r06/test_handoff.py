import unittest
from types import SimpleNamespace
from rua_r06.handoff import handover


class Boundary(unittest.TestCase):
    def test_locked_late_busy(self):
        s=SimpleNamespace(unknown=False,readonly=False,log=SimpleNamespace(inflight=None),diagnostic=None)
        x=dict(steps=110,status='confirmed',locked=False,
               contact_checks=dict(empty=False,supported=False,opposed_recent=True))
        r=dict(status='partial',reason='visual_revocation',execution='e',steps=110,
               monitor=dict(execution='e',end=110,brake={'changed':True}))
        self.assertTrue(handover(s,r,x))
        for k,v in [('steps',111),('locked',True),('status','unknown'),('contact_checks',None)]:
            self.assertFalse(handover(s,r,dict(x,**{k:v})))
        for field in ('unknown','readonly','diagnostic'):
            setattr(s,field,True)
            self.assertFalse(handover(s,r,x))
            setattr(s,field,False)
        self.assertFalse(handover(s,dict(r,execution='wrong'),x))
        s.log.inflight='other'
        self.assertFalse(handover(s,r,x))
