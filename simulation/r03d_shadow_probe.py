"""Compare proposed previews at the recorded D19 acquisition. No solver control."""
import json,hashlib
from pathlib import Path
import numpy as np
from r03_plan import predict
from r01_session import resolve

def reproduce():
    src=Path('r03c_data/D19')
    run=Path('runs')/json.loads(src.with_suffix('.json').read_bytes())['id']
    hashes=json.loads((src/'files.json').read_bytes())
    for file in ['9.npz','actual.xml']:
        assert hashlib.sha256((run/file).read_bytes()).hexdigest()==hashes[file]
    r,=[e['record'] for e in map(json.loads,next(src.glob('?'*32+'.jsonl')).open()) if e['kind']=='workspace_plan' and e['record']['ref']=='p2']
    outputs={}
    with np.load(run/'9.npz') as p:
        for label in ('original','baseline','retained'):
            if label=='original':a=r['args']
            else:
                msg=json.loads(Path('r03d_data/D21',label+'.response').read_bytes())['choices'][0]['message']
                f,=msg['tool_calls']
                assert f['function']['name']=='preview_move'
                a=json.loads(f['function']['arguments'])
            assert a['frame']=='world'
            goal=resolve({k:v for k,v in a.items() if k!='motion_criteria'},dict(status='confirmed',locked=False,id=r['state'],eef=p['eef'].tolist(),quat=p['quat'].tolist(),base_z=float(p['base_z']),surface=float(p['surface'])))
            v=predict(run/'actual.xml',p,p['arm_q'],goal,locate=True,inspect_gap=True)
            outputs[label]=dict(xyz=a['xyz_m'],peak=v['peak'],end=v['end'])
            if label=='original':assert v['peak']==r['prediction']['peak'] and v['end']==r['prediction']['end']
    return outputs
if __name__=='__main__': print(json.dumps(reproduce(),indent=2))
