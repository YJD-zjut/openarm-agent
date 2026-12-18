"""Read-only cross-check of Monitor Information against D01 Panda observations."""
from pathlib import Path
import json,hashlib
import numpy as np
from rua_perception.observation import Identity,Observation
from rua_perception.state import SelfWorld

def check():
    root=Path('r03c_data/D01')
    src=Path('runs')/json.loads((root.parent/'D01.json').read_bytes())['id']
    path=src/'7.npz'
    assert hashlib.sha256(path.read_bytes()).hexdigest()==json.loads((root/'files.json').read_bytes())[path.name]
    with np.load(path) as z:d=dict(z)
    msgs=json.loads((root/'12.wire.refs').read_bytes())['messages']
    obs=[json.loads(m['content'][0]['text']) for m in msgs if isinstance(m['content'],list) and m['content'][0].get('text','').startswith('{"snapshot"')][-1]
    sn,b=obs['snapshot'],obs['body']
    assert sn['state_id']==b['id'] and float(d['time'])==b['time'] and np.array_equal(d['eef'],sn['eef'])
    state=dict(state_id=b['id'],body_id='Panda',frame='world',time_s=b['time'],tcp_m=sn['eef'])
    sw=SelfWorld()
    sw.record_body(state)
    for camera in ('agentview','robot0_eye_in_hand'):
        ident=Identity(sn['snapshot_id'],b['id'],camera,b['time'],'world','Panda-D01')
        o=Observation(ident,d[camera],d[camera+'_z'],d[camera+'_K'],d[camera+'_T'],state)
        sw.attach(o)
        assert o.provenance('different')['historical'] and not o.provenance(b['id'])['historical']
    matches={}
    for line in next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines():
        e=json.loads(line)
        if e['kind']!='receipt':continue
        r=e['result']
        q=r.get('query',{})
        if q.get('snapshot_id')!=sn['snapshot_id'] or 'world_delta_m' not in r:continue
        assert r['state_id']==b['id'] and r['measured_sim_s']==b['time']
        v=sw.surface_relation(sn['snapshot_id'],q['camera'],[q['x'],q['y']])
        assert v['surface_m']==r['world_m'] and v['tcp_to_visible_surface_world_m']==r['world_delta_m']
        matches[e['call_id']]=q
    assert matches
    return matches
if __name__=='__main__':print(json.dumps(check(),indent=2))
