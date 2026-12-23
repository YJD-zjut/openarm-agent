import json,unittest
from rua_r05.sensors import SensorSession
from rua_r05.plan_image_view import PlanImageMixin

class WithImages(PlanImageMixin,SensorSession):pass

def choice(*calls):
    return dict(finish_reason='tool_calls',message=dict(tool_calls=[
        dict(type='function',id=str(i),function=dict(name=n,arguments=json.dumps(a)))
        for i,(n,a) in enumerate(calls)]))

class PureReads(unittest.TestCase):
    def test_dual_projection_native_request_preserves_parameters(self):
        s=object.__new__(WithImages);s.diagnostic=None
        args=[dict(ref='p6',camera=c) for c in ('agentview','robot0_eye_in_hand')]
        got=s.parse_calls(choice(*[('plan_image',a) for a in args]),{'snapshot_id':'same'},spatial=True)
        self.assertEqual(got,[(str(i),'plan_image',a) for i,a in enumerate(args)])
        for pair in (('gripper',{'command':'close'}),('observe',{})):
            got=s.parse_calls(choice(('plan_image',args[0]),pair),{'snapshot_id':'same'},spatial=True)
            self.assertTrue(all(n=='invalid_batch' for _,n,_ in got))
        self.assertTrue(all(n=='invalid_batch' for _,n,_ in s.parse_calls(
            choice(*[('plan_image',a) for a in args]),None,spatial=True)))

    def test_isolated_history_pair_does_not_require_live_snapshot(self):
        s=object.__new__(WithImages);s.diagnostic={'physical_stop':'not established'};s.unknown=s.readonly=True;s.snapshot=None
        got=s.parse_calls(choice(('last_receipt',{}),('sensor_history',{})),None,spatial=True)
        self.assertEqual([n for _,n,_ in got],['last_receipt','sensor_history'])
        got=s.parse_calls(choice(('sensor_history',{}),('gripper',{'command':'close'})),None,spatial=True)
        self.assertTrue(all(n=='invalid_batch' for _,n,_ in got))
        self.assertTrue(s.unknown and s.readonly);self.assertIsNone(s.snapshot)
        dup=choice(('last_receipt',{}),('sensor_history',{}));dup['message']['tool_calls'][1]['id']='0'
        with self.assertRaises(ValueError):s.parse_calls(dup,None,spatial=True)
