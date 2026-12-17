"""Z01 independent recomputation from stored packets and actual HTTP payload."""
import base64,hashlib,io,json,sys
from pathlib import Path
import numpy as np
from PIL import Image

def check(root):
    log,=root.glob('?'*32+'.jsonl')
    rows=list(map(json.loads,log.read_bytes().splitlines()))
    detail,=[r for r in rows if r['kind']=='detail']
    result=detail['result']
    decision,=[r for r in rows if r['id']==detail['decision']]
    src=result['camera']
    packet=root/f"{result['packet']}.npz"
    full=np.load(packet)
    old=np.load(root/'1.npz')
    assert float(full['time'])==float(old['time'])==result['sim_s']
    assert np.allclose(full['T'],old[src+'_T'])
    assert np.allclose(full['K'][:2],2*old[src+'_K'][:2])
    x,y=result['origin_native']
    raw=(root/'2.wire').read_bytes()
    w=json.loads(raw)
    png=base64.b64decode(w['messages'][-1]['content'][0]['image_url']['url'].split(',')[1])
    assert hashlib.sha256(png).hexdigest()==result['tile_sha256']
    assert np.array_equal(np.asarray(Image.open(io.BytesIO(png))),full['rgb'][y:y+384,x:x+384])
    assert any(r['kind']=='delivery' and r['accepted_response'] and r['wire']==hashlib.sha256(raw).hexdigest()
               and decision['intent']['call_id'] in r['receipt_ids'] for r in rows)
    point=result['center_surface']
    u,v=point['native_pixel']
    assert [u,v]==[x+192,y+192] and point['depth_m']==full['z'][v,u]
    p=np.linalg.inv(full['T'])@np.r_[point['world_m'],1]
    assert abs(p[2]-point['depth_m'])<1e-8
    err=np.linalg.norm((full['K']@p[:3])[:2]/p[2]-[u+.5,v+.5])
    assert err<1e-6
    return dict(run=root.name,decision=decision,detail=detail,reprojection_px=err,
        usage=[json.loads((root/f'{i}.response').read_bytes())['usage'] for i in (1,2)],
        hashes={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in root.iterdir() if f.is_file()})
if __name__=='__main__':
    print(json.dumps(check(Path(sys.argv[1])),indent=2))
