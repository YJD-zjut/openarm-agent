"""S04 saved states, diagnostic visible colour support, no physics or inference."""
import hashlib,json,sys,uuid
from pathlib import Path
import numpy as np
from PIL import Image
from model import make,mj,K
from rua_perception.multiscale import render

def run(folder,out):
    out.mkdir(exist_ok=False)
    sha=hashlib.sha256((folder/'physics.npz').read_bytes()).hexdigest()
    assert sha=='645e856d59af3aa17a2f62487c7ac3c8001dabcf39996c2c2f54e2973f294e2a'
    config=json.loads((folder/'config.json').read_text())
    trace=np.load(folder/'physics.npz')
    model=make(config)
    model.vis.global_.offwidth=1280
    model.vis.global_.offheight=960
    data=mj.MjData(model)
    rows=[]
    for i in (44,len(trace['time'])-1):
        for field in ('qpos','qvel','ctrl'):
            getattr(data,field)[:]=trace[field][i]
        data.time=trace['time'][i]
        mj.mj_forward(model,data)
        body=dict(state_id=f'{sha}:{i}',time_s=data.time)
        small={}
        for scale in (1,2):
            with mj.Renderer(model,height=480*scale,width=640*scale) as renderer:
                for cam in ('d415','d435'):
                    o=render(model,data,renderer,cam,body,'base','post hoc MuJoCo render')
                    key=f'{i}-{cam}-{scale}'
                    Image.fromarray(o.rgb).save(out/(key+'.png'))
                    np.savez_compressed(out/(key+'.npz'),z=o.view.depth,K=o.K,T=np.array(o.view.source['T_base_camera']))
                    r,g,b=o.rgb.astype(float).transpose(2,0,1)
                    mask=(r>45)&(r>1.8*g)&(r>1.8*b)&o.view.valid
                    pts=o.view.xyz[mask]
                    row=dict(name=key,identity=o.provenance(),intrinsics=o.K.tolist(),
                             red_valid=int(mask.sum()),median_visible_m=np.median(pts,axis=0).tolist() if len(pts) else None)
                    if scale==1:
                        small[cam]=o
                        if i==44:
                            saved=folder/('44d650bd85824e0b94387720ecefe8bb'+cam)
                            row['matches_archived_rgb']=np.array_equal(o.rgb,np.array(Image.open(saved.with_suffix('.png'))))
                            row['matches_archived_depth']=np.array_equal(o.view.depth,np.load(saved.with_suffix('.npy')))
                    else:
                        low=small[cam]
                        row['changed_vs_repeated_pixels']=int(np.count_nonzero(np.any(o.rgb!=low.rgb.repeat(2,0).repeat(2,1),axis=2)))
                        assert np.allclose(o.view.source['T_base_camera'],low.view.source['T_base_camera'])
                        assert o.identity.snapshot_id!=low.identity.snapshot_id
                        if len(pts):
                            samples=pts[::max(1,len(pts)//250)]
                            checks=low.project_evidence(o,samples)['points']
                            delta=[abs(p['depth_minus_expected_m']) for p in checks if p['depth_m'] is not None]
                            row.update(samples=len(samples),valid=len(delta),median_abs_depth_delta_m=float(np.median(delta)) if delta else None)
                    rows.append(row)
        assert data.time==trace['time'][i] and np.array_equal(trace['qpos'][i],data.qpos)
    (out/'report.json').write_text(json.dumps(rows,indent=2))
    return rows

if __name__=='__main__':
    if not __debug__:raise SystemExit('assertions required')
    folder=Path(sys.argv[2])/('DM-resolution-'+uuid.uuid4().hex[:12])
    print(folder,flush=True)
    run(Path(sys.argv[1]),folder)
