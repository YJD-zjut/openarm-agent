import copy,unittest
from types import SimpleNamespace
from rua_r05.plan_catalogue import catalogue,CatalogueMixin


class Catalogue(unittest.TestCase):
    def setUp(self):
        self.records={'p1':dict(ref='p1',state='body10',snapshot='image10',args={'xyz_m':[1,2,3]},
            prediction=dict(peak={'palm':0},end={'palm':0},samples=4,expected=4,aperture={'visible_samples':10},limits='unknown hidden space'))}
    def test_source_separation_no_rank_or_permission_and_copy(self):
        before=copy.deepcopy(self.records)
        x=catalogue(self.records,dict(state_id='body10',snapshot_id='image10'))
        self.assertTrue(x['previews'][0]['same_capture'])
        self.assertIsNone(x['previews'][0]['execution_authorization'])
        self.assertIsNone(x['previews'][0]['physical_result'])
        x['previews'][0]['original_args']['xyz_m'][0]=100
        self.assertEqual(self.records,before)
    def test_stale_state_capture_and_empty_catalogue(self):
        for snapshot in (None,dict(state_id='body11',snapshot_id='image10'),dict(state_id='body10',snapshot_id='image11')):
            self.assertFalse(catalogue(self.records,snapshot)['previews'][0]['same_capture'])
        self.assertEqual(catalogue({},None)['previews'],[])
    def test_integrity_error_not_silent_false_success(self):
        self.records['p1']['ref']='other'
        with self.assertRaises(ValueError):catalogue(self.records,None)
    def test_scoped_native_read_no_current_body_or_execution_calls(self):
        class Parent:
            diagnostic=None
            model_tools=[]
            def actor(self,*a):return ('parent',a)
            def event(self,*a,**kw):self.events.append((a,kw))
            def feedback(self,cid,r):return r
        class Session(CatalogueMixin,Parent):pass
        s=Session();s.seen=set();s.source='self';s.events=[];s.plans=self.records;s.snapshot=None
        # No arm/current/control surface is supplied: this query cannot require it.
        s.unknown=True;s.readonly=True
        self.assertEqual(len(s.actor('a','plan_catalogue',{})['previews']),1)
        self.assertTrue(s.unknown and s.readonly)
        with self.assertRaises(ValueError):s.actor('a','plan_catalogue',{})
        self.assertEqual(s.actor('b','plan_catalogue',{'execute':True})['status'],'not_started')
        self.assertEqual(s.actor('c','move',{})[0],'parent')
        s.diagnostic={'reason':'original isolation'}
        self.assertFalse(s.model_tools)
        self.assertEqual(s.actor('d','plan_catalogue',{})[0],'parent')
