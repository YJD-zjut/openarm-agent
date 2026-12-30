"""W016. Offline only. Counterfactual self masks and independent fixture rendering."""
import sys, json, hashlib
from pathlib import Path
import numpy as np
import mujoco as mj
from scipy.ndimage import maximum_filter
from r03_plan import Static, hand, rays, kinds, cloud

def render(r,d,c,own):
    opt=mj.MjvOption()
    opt.geomgroup[:]=0
    opt.geomgroup[1]=1
    opt.sitegroup[:]=0
    if own is None:
        r.update_scene(d,camera=c,scene_option=opt)
    else:
        groups=d.model.geom_group
        old=groups.copy()
        try:
            groups[:]=0
            groups[list(own)]=1
            r.update_scene(d,camera=c,scene_option=opt)
        finally:
            groups[:]=old
    # robosuite binding_utils reads depth on normal render. Keep default
    # Renderer depth as a paired diagnostic, never infer IDs from an edge.
    r.render()
    raw=np.empty((r.height,r.width),np.float32)
    con=r._mjr_context
    mj.mjr_readPixels(None,raw,mj.MjrRect(0,0,r.width,r.height),con)
    if con.readDepthMap==mj.mjtDepthMap.mjDEPTH_ZEROFAR:
        raw=1-raw
    else:
        assert con.readDepthMap==mj.mjtDepthMap.mjDEPTH_ZERONEAR
    m=d.model
    near=m.vis.map.znear*m.stat.extent
    far=m.vis.map.zfar*m.stat.extent
    regular=near/(1-raw[::-1]*(1-near/far))
    r.enable_depth_rendering()
    dep=r.render().copy()
    r.disable_depth_rendering()
    r.enable_segmentation_rendering()
    ids=r.render()[:,:,0].copy()
    r.disable_segmentation_rendering()
    if own is not None:
        assert set(np.unique(ids))<=own|{-1},np.unique(ids)
    return dep,ids,regular

def retained(z,robot):
    return ((kinds(z,robot,.003)=='occupied') &
            (z < -maximum_filter(np.where(robot>0,-robot,-np.inf),size=3)-.003))

def audit(p):
    tag,=[x for x in ('R08S014','R08S015') if json.loads((Path(__file__).parent/'results'/x/'goals.json').read_bytes())['run']==p.name]
    mfest=Path(__file__).parent/'results'/tag/'originals.sha256'
    dig={k:v for v,k in (r.split('  ',1) for r in mfest.read_text().splitlines())}
    def checked(f):
        assert hashlib.sha256(f.read_bytes()).hexdigest()==dig[p.name+'/'+str(f.relative_to(p))]
        return f
    s=Static(checked(p/'actual.xml'))
    m,d=s.m,s.d
    own={i for i,b in enumerate(m.geom_bodyid) if b in s.robot and m.geom_group[i]==1}
    environment={i for i,b in enumerate(m.geom_bodyid) if b not in s.robot and m.geom_group[i]==1}
    g=m.geom('gripper0_hand_collision').id
    n,b=hand(m)[g]
    c='robot0_eye_in_hand'
    trace=list(map(json.loads,checked(p/'evaluation/trace.jsonl').read_bytes().splitlines()))
    events=list(map(json.loads,checked(next(p.glob('?'*32+'.jsonl'))).read_bytes().splitlines()))
    assert events[-1]['kind']=='end'
    out={}
    with mj.Renderer(m,384,384) as r:
        for e in events:
            if e['kind']=='sample':
                src=e['source_index']
                with np.load(checked(p/f'{src}.npz'),allow_pickle=False) as a:
                    k=int(a['steps'])
                    if k in out:raise ValueError('duplicate')
                    row=trace[k-1]
                    assert row['step']==k
                    d.qpos[:]=row['state'][1:1+m.nq]
                    s.reset(d.qpos.copy())
                    ref,labels,scene_z=render(r,d,c,None)
                    _,_,external_z=render(r,d,c,environment)
                    # No object pose inputs in self-only comparison.
                    d.qpos[:]=m.qpos0
                    d.qpos[:7]=a['arm_q']
                    d.qpos[7:9]=a['jaw']
                    s.reset(d.qpos.copy())
                    z=a[c+'_z']
                    rz,ri,self_z=render(r,d,c,own)
                    base=retained(z,rays(s,a,c,0))
                    half=retained(z,rays(s,a,c,.5))
                    same=(ri>=0)&(abs(rz-z)<=.003)
                    normal=abs(self_z-z)<=.003
                    oracle=np.isin(labels,list(own))
                    consistent=abs(ref-z)<=.003
                    def counts(mask):
                        return dict(pixels=int(mask.sum()),self_agree=int((mask&oracle&consistent).sum()),
                                    other_agree=int((mask&~oracle&consistent).sum()),
                                    unresolved=int((mask&~consistent).sum()))
                    out[k]=dict(source=src,base_self_and_external=int((base&normal&(abs(external_z-z)<=.003)).sum()),normal_removed=counts(base&normal),
                        normal_left=counts(base&~normal),
                        same_as_full=int((base&normal&(abs(scene_z-z)<=.003)).sum()),base=counts(base),half=counts(half),
                        raster_removed=counts(base&same),raster_left=counts(base&~same),plans={})
                    pts=cloud(a)[c]
                    assert len(pts)==z.size
                    pts=pts.reshape(*z.shape,3)[base]
            if e['kind']!='workspace_plan' or k!=211 or tag!='R08S015':continue
            rec=e['record']
            best=None
            for q in e['joints']:
                d.qpos[:7]=q
                mj.mj_fwdPosition(m,d)
                center=d.geom_xpos[g]
                near=np.flatnonzero(np.linalg.norm(pts-center,axis=1)<=m.geom_rbound[g])
                hit=near[(((pts[near]-center)@d.geom_xmat[g].reshape(3,3)@n.T+b)<=0).all(axis=1)]
                if best is None or len(hit)>len(best):best=hit
            mask=np.zeros_like(base)
            mask.flat[np.flatnonzero(base)[best]]=True
            assert mask.sum()==rec['prediction']['peak']['palm']
            out[k]['plans'][rec['ref']]=dict(original=counts(mask),same_depth=counts(mask&same),
                normal_matches=counts(mask&normal),external_matches=int((mask&(abs(external_z-z)<=.003)).sum()),normal_max_error_mm=float(abs(self_z-z)[mask].max()*1000),
                rendered_scene_max_error_mm=float(abs(scene_z-z)[mask].max()*1000),
                half_kept=counts(mask&half),geom_ids=np.unique(labels[mask]).tolist(),
                pixel_rows=np.unique(np.where(mask)[0]).tolist())
    return out

if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2))
