import json
from types import SimpleNamespace as NS
import unittest
from rua_r05.test_world_delta import setup,Candidate
from rua_r07b.spatial import SpatialRead,describe


def hand():
    return dict(time=1,site_world_m=[0,0,.075],site_to_world=[[1,0,0],[0,1,0],[0,0,1]],
        jaw_axis_world=[0,1,0],boxes=[dict(link=n+'_tip',center_site_m=[0,y,0],
        half_site_m=[.01,.001,.005]) for n,y in [('left',.03),('right',-.03)]])


class Echo:
    def feedback(self,cid,result):
        return result


class Checks(unittest.TestCase):
    def test_orientation(self):
        h=hand()
        self.assertAlmostEqual(describe(h,[0,0,.054])['surface_z_minus_lowest_pad_m'],-.016)
        h['site_to_world']=[[0,0,1],[0,1,0],[-1,0,0]]
        self.assertAlmostEqual(describe(h,[0,0,.054])['surface_z_minus_lowest_pad_m'],-.011)
        h['boxes'].pop()
        with self.assertRaises(ValueError):describe(h,[0,0,.054])

    def test_capabilities(self):
        s=setup(type('Read',(SpatialRead,Candidate),{}))
        before=setup(Candidate).model_tools
        after=s.model_tools
        for t in after:
            f=t['function']
            if f['name'] in ('move','preview_move'):
                self.assertIn('offset',f['parameters']['properties']['xyz_m']['description'])
        self.assertEqual([x['function']['name'] for x in before],[x['function']['name'] for x in after])
        self.assertEqual(before,setup(Candidate).model_tools)

    def test_identity(self):
        s=type('Read',(SpatialRead,Echo),{})()
        s.snapshot=dict(snapshot_id='s',state_id='x')
        s.unknown=False
        s.current=lambda:dict(id='x',time=1)
        s.log=NS(inflight=False)
        s.arm=NS(data={'hand':json.dumps(hand())})
        r=dict(status='read',query={'snapshot_id':'s'},world_m=[0,0,.054],state_id='x',measured_sim_s=1)
        self.assertIn('pad_world_z_m',s.feedback('a',r)['pad_relation'])
        self.assertNotIn('pad_relation',s.feedback('a',dict(r,state_id='y')))
        self.assertIn('unknown',s.feedback('a',dict(r,measured_sim_s=2))['pad_relation'])
        s.log.inflight=True
        self.assertIs(s.feedback('a',r),r)
