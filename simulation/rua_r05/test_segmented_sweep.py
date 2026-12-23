import unittest,tempfile,json
from pathlib import Path
from hashlib import sha256
import numpy as np
from rua_r05.segmented_sweep import evaluate

class Segmented(unittest.TestCase):
    def test_full_candidates_empty_and_foreign_image(self):
        source=Path(__file__).parent/'results/D143'
        manifest=json.loads((source/'inputs.json').read_bytes())
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            for camera in ('agentview','robot0_eye_in_hand'):
                for i,query in enumerate(('blue cube','yellow rectangular box')):
                    masks=np.zeros((2 if i==0 else 1,384,384),dtype=bool)
                    masks[:,200:205,180:185]=True
                    p=folder/(camera+'-'+str(i))
                    np.savez_compressed(p.with_suffix('.npz'),masks=masks)
                    meta=dict(query=query,case=camera,request_id='R05D143/'+camera+'/'+str(i),
                        image_sha256=manifest['files'][camera+'.png'],score_threshold=.5,mask_threshold=.5,
                        source=dict(run='a7ffc51b554c45a5be01bbd308611ceb',step=225,sim_s=11.250000000000426,camera=camera),
                        instances=len(masks),pixels=[int(m.sum()) for m in masks],
                        scores=[.8]*len(masks),boxes_xyxy=[[180,200,185,205]]*len(masks),
                        mask_array_sha256=sha256(masks.tobytes()).hexdigest(),physical_identity=None,grasp_authorized=False)
                    p.with_suffix('.json').write_text(json.dumps(meta))
            result=evaluate(source,folder)
            self.assertEqual([len(r['pairs']) for r in result['rows']],[2,2])
            p=folder/'agentview-0.json';original=json.loads(p.read_text())
            wrong=dict(original,image_sha256='foreign');p.write_text(json.dumps(wrong))
            with self.assertRaisesRegex(ValueError,'image/config'):evaluate(source,folder)
            empty=np.zeros((0,384,384),dtype=bool)
            np.savez_compressed(p.with_suffix('.npz'),masks=empty)
            original.update(instances=0,pixels=[],scores=[],boxes_xyxy=[],mask_array_sha256=sha256(empty.tobytes()).hexdigest())
            p.write_text(json.dumps(original))
            self.assertEqual(evaluate(source,folder)['rows'][0]['pairs'],[])
