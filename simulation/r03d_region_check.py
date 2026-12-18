"""Offline cross-review: real model pixels as one-point masks, no instance assertion."""
import json,sys,hashlib
import numpy as np
from pathlib import Path
from rua_perception.observation import Identity,Observation
from rua_perception.state import SelfWorld

def check(tag):
    p=Path('r03c_data')/tag
    src=Path('runs')/json.loads(p.with_suffix('.json').read_bytes())['id']
    hashes=json.loads((p/'files.json').read_bytes())
    sw=SelfWorld()
    receipts=[]
    for e in map(json.loads,next(p.glob('?'*32+'.jsonl')).read_bytes().splitlines()):
        if e['kind']=='sample':
            b=e['state']
            sid=e['snapshot_id']
            state=dict(state_id=b['id'],body_id='Panda',frame='world',time_s=b['time'],tcp_m=b['eef'])
            sw.record_body(state)
            path=src/(str(e['source_index'])+'.npz')
            assert hashlib.sha256(path.read_bytes()).hexdigest()==hashes[path.name]
            with np.load(path) as z:
                assert float(z['time'])==b['time'] and np.array_equal(z['eef'],b['eef'])
                for c in ('agentview','robot0_eye_in_hand'):
                    i=Identity(sid,b['id'],c,b['time'],'world',tag)
                    sw.attach(Observation(i,z[c],z[c+'_z'],z[c+'_K'],z[c+'_T'],state))
        if e['kind']!='receipt':continue
        r=e['result']
        if 'world_delta_m' not in r or 'query' not in r:continue
        q=r['query']
        mask=np.zeros((384,384),bool)
        mask[q['y'],q['x']]=True
        rec=sw.record_region(e['call_id'],q['snapshot_id'],q['camera'],mask)
        m=rec['measurement']
        assert m['state_id']==r['state_id'] and m['time_s']==r['measured_sim_s']
        assert m['position_m']==r['world_m'] and rec['valid']==1
        receipts.append(e['call_id'])
    return receipts
if __name__=='__main__':print(json.dumps({t:check(t) for t in sys.argv[1:]},indent=2))
