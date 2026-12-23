from types import SimpleNamespace
from pathlib import Path
import unittest
import numpy as np
from scipy.spatial.transform import Rotation
from rua_r05.roll_options import RollOptions,orientations
from rua_r05.duplex import DuplexSession


class Read(RollOptions,DuplexSession):
    def current(self):return self.state
    def event(self,*args,**kw):pass
    def feedback(self,cid,r):return r


class TestOptions(unittest.TestCase):
    def test_geometry(self):
        for rot in Rotation.random(20,random_state=23):
            target=dict(xyz=[1,2,3],quat=rot.as_quat())
            result=list(orientations(target))
            self.assertEqual(len(result),8)
            for angle,a in result:
                self.assertEqual(target['xyz'],a['xyz_m'])
                frame=Rotation.from_quat(a['orientation']['quat_xyzw'])
                np.testing.assert_allclose(frame.apply([0,0,1]),rot.apply([0,0,1]),atol=1e-14)
                self.assertAlmostEqual((rot.inv()*frame).magnitude(),abs(angle))
        for values in ([],[True],['0'],[float('nan')],[4]):
            with self.assertRaises(ValueError):list(orientations(target,values))

    def test_protocol(self):
        s=object.__new__(Read)
        s.diagnostic=None
        s.log=SimpleNamespace(inflight=False)
        s.unknown=False
        s.source='self'
        s.seen=set()
        s.plans={'p1':{'snapshot':'old'}}
        s.state={}
        s.snapshot={'snapshot_id':'new'}
        call=dict(id='x',type='function',function=dict(name='compare_rolls',arguments='{"ref":"p1"}'))
        choice=dict(message=dict(tool_calls=[call]),finish_reason='tool_calls')
        self.assertEqual(s.parse_calls(choice,s.snapshot,spatial=True)[0][1],'compare_rolls')
        import copy
        mixed=copy.deepcopy(choice)
        mixed['message']['tool_calls'].append(dict(call,id='y'))
        self.assertEqual([x[1] for x in s.parse_calls(mixed,s.snapshot,spatial=True)],['compare_rolls']*2)
        mixed['message']['tool_calls'][1]['function']=dict(name='move',arguments='{}')
        self.assertEqual([x[1] for x in s.parse_calls(mixed,s.snapshot,spatial=True)],['invalid_batch']*2)
        for i,a in enumerate(({},dict(ref='p1',execute=True),dict(ref='p1'),dict(ref='p2'))):
            self.assertFalse(s.actor(str(i),'compare_rolls',a)['dispatched'])
        s.unknown=True
        with self.assertRaises(RuntimeError):s.actor('a','compare_rolls',dict(ref='p1'))


def replay(root):
    import json
    from r03b import signature
    from rua_r05.signal_history import one,check
    events=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    rec=one(e['record'] for e in events if e['kind']=='workspace_plan' and e['record']['ref']=='p3')
    snap=one(e for e in events if e['kind']=='sample' and e['snapshot_id']==rec['snapshot'])
    s=object.__new__(Read)
    s.state=snap['state']
    s.snapshot=dict(snapshot_id=rec['snapshot'],state_id=rec['state'])
    with np.load(root/f"{snap['source_index']}.npz") as f:s.arm=SimpleNamespace(run=root,data=dict(f))
    s.plans={'p3':rec}
    s.bindings={'p3':signature(s.state,s.arm.data)}
    s.diagnostic=None
    s.unknown=False
    s.log=SimpleNamespace(inflight=False)
    s.seen=set()
    s.source='self'
    out=s.actor('probe','compare_rolls',dict(ref='p3'))
    check(out['status']=='read',str(out))
    rows=out['comparisons']
    check(len(rows)==8 and list(s.plans)==['p3'],'plan mutation')
    check(one(row for row in rows if row['roll_rad']==0)['peak']==rec['prediction']['peak'],'parity')
    return out


if __name__=='__main__':
    import sys,json
    print(json.dumps(replay(Path(sys.argv[1])),indent=2))
