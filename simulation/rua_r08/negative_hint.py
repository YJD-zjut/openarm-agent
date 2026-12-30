"""Negative control: replace ONLY reference self depth, never physical data."""
import sys,json
from pathlib import Path
from unittest.mock import patch
import numpy as np
from rua_r08.palm_hint import explain

def run(p):
    for r in map(json.loads,next(p.glob('?'*32+'.jsonl')).open()):
        if r['kind']=='sample':snap=r
        if r['kind']=='workspace_plan' and r['record']['ref']=='p9':
            assert snap['snapshot_id']==r['record']['snapshot']
            with np.load(p/f"{snap['source_index']}.npz",allow_pickle=False) as z:
                with patch('rua_r08.palm_hint.self_depth',return_value=np.full((384,384),np.nan)):
                    v=explain(p/'actual.xml',z,r['joints'],r['record']['prediction'])
            assert v['views']['robot0_eye_in_hand']==dict(points=399,self_depth_consistent=0)
            return dict(control='synthetic self depth missing only',result=v)
    raise ValueError('no p9')
if __name__=='__main__':print(json.dumps(run(Path(sys.argv[1])),indent=2))
