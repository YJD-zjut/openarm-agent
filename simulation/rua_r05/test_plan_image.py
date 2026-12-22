import unittest
from pathlib import Path
import json,numpy as np
import mujoco as mj
from rua_r05.plan_image import vertices,draw


class Geometry(unittest.TestCase):
    def test_compiled_box_dimensions_not_hardcoded_pad_sizes(self):
        m=mj.MjModel.from_xml_string('<mujoco><worldbody><geom type="box" size=".01 .02 .03"/></worldbody></mujoco>')
        p=vertices(m,0)
        self.assertEqual(p.shape,(8,3))
        np.testing.assert_allclose(p.min(0),[-.01,-.02,-.03])
        np.testing.assert_allclose(p.max(0),[.01,.02,.03])
    def test_wrong_source_and_path_refused_before_loading_model(self):
        record=dict(state='state',snapshot='snap',prediction=dict(samples=2))
        snapshot=dict(state_id='state',snapshot_id='snap')
        with self.assertRaisesRegex(ValueError,'identity mismatch'):
            draw('no-model',{},record,[], 'agentview',source_snapshot=dict(snapshot,state_id='other'))
        with self.assertRaisesRegex(ValueError,'path/source mismatch'):
            draw('no-model',{'arm_q':np.zeros(7)},record,[[0]*7], 'agentview',source_snapshot=snapshot)
        with self.assertRaisesRegex(ValueError,'unknown camera'):
            draw('no-model',{},record,[],'oracle',source_snapshot=snapshot)

    @unittest.skipUnless(Path('/tmp/r05sync/S011-preview-counterfactual.json').exists(),'original S011 diagnostic unavailable')
    def test_original_sampled_hand_image_is_source_preserving(self):
        p=Path('/home/yjd/openarm_agent/sim_ws/hc/r05-evidence/simulation/runs/5f419a2c811e4171a0657414793bbda6')
        x=json.loads(Path('/tmp/r05sync/S011-preview-counterfactual.json').read_text());pred=x['hypothetical_preview']
        record=dict(ref='same-original-goal',state=x['sample']['state']['id'],snapshot=x['sample']['snapshot_id'],prediction=pred)
        snapshot=dict(state_id=record['state'],snapshot_id=record['snapshot'])
        with np.load(p/'20.npz',allow_pickle=False)as z:packet=dict(z)
        original={k:v.copy()for k,v in packet.items()}
        image,meta=draw(p/'actual.xml',packet,record,pred['joints'],'agentview',source_snapshot=snapshot)
        self.assertEqual(image.shape,(384,384,3))
        self.assertEqual(meta['target'],pred['target'])
        self.assertNotEqual(meta['raw_pixel_sha256'],meta['output_pixel_sha256'])
        self.assertEqual({r['geom']for r in meta['geometry']},{66,68,69,71,72})
        for k,v in original.items():np.testing.assert_array_equal(packet[k],v)
