"""R08 Panda only. Report source ambiguity, never filter or authorize."""
import time
import mujoco as mj
import numpy as np
from scipy.spatial import cKDTree
from r03_plan import Static, cloud, hand, rays, kinds, maximum_filter

def self_depth(s,c,r):
    m=s.m
    own={i for i,b in enumerate(m.geom_bodyid) if b in s.robot and m.geom_group[i]==1}
    if not own or m.cam_bodyid[m.camera(c).id] not in s.robot|{0,1}:
        raise ValueError('unexpected camera or body')
    opt=mj.MjvOption()
    opt.geomgroup[:]=0
    opt.geomgroup[1]=1
    opt.sitegroup[:]=0
    old=m.geom_group.copy()
    try:
        m.geom_group[:]=0
        m.geom_group[list(own)]=1
        r.update_scene(s.d,camera=c,scene_option=opt)
    finally:
        m.geom_group[:]=old
    for g in r.scene.geoms[:r.scene.ngeom]:
        if g.objtype!=mj.mjtObj.mjOBJ_GEOM or g.objid not in own:
            raise ValueError('nonrobot geometry')
    r.render()
    raw=np.empty((r.height,r.width),np.float32)
    con=r._mjr_context
    mj.mjr_readPixels(None,raw,mj.MjrRect(0,0,r.width,r.height),con)
    if con.readDepthMap==mj.mjtDepthMap.mjDEPTH_ZEROFAR:
        raw=1-raw
    elif con.readDepthMap!=mj.mjtDepthMap.mjDEPTH_ZERONEAR:
        raise ValueError('unsupported depth')
    near=m.vis.map.znear*m.stat.extent
    far=m.vis.map.zfar*m.stat.extent
    result=near/(1-raw[::-1]*(1-near/far))
    return np.where(raw[::-1]<1,result,np.nan)

def sources(s,packet):
    d=s.d
    d.qpos[:]=s.m.qpos0
    d.qpos[:7]=packet['arm_q']
    d.qpos[7:9]=packet['jaw']
    s.reset(d.qpos.copy())
    views={}
    with mj.Renderer(s.m,384,384) as r:
        for c,points in cloud(packet).items():
            z=packet[c+'_z']
            if z.shape!=(384,384) or len(points)!=z.size or not (np.isfinite(z)&(z>0)).all():
                raise ValueError('missing depth')
            robot=rays(s,packet,c,0)
            mask=(kinds(z,robot,.003)=='occupied') & (z < -maximum_filter(np.where(robot>0,-robot,-np.inf),size=3)-.003)
            depth=self_depth(s,c,r)
            views[c]=(cKDTree(points[mask.ravel()]),abs(z[mask]-depth[mask])<=.003)
    return views

def explain(xml,packet,path,pred,*,cache=None):
    q=np.asarray(path)
    if (pred['end'] is None or pred['samples']!=pred['expected'] or
        q.shape!=(pred['samples'],7) or not len(q) or not np.isfinite(q).all()
        or not np.array_equal(q[0],packet['arm_q'])):
        raise ValueError('path mismatch')
    if cache is not None and 'geometry' in cache:
        s,views=cache['geometry']
    else:
        s=Static(xml)
        views=sources(s,packet)
        if cache is not None:
            cache['geometry']=s,views
    m,d=s.m,s.d
    g=m.geom('gripper0_hand_collision').id
    n,b=hand(m)[g]
    counts=[]
    for j in q:
        d.qpos[:7]=j
        mj.mj_fwdPosition(m,d)
        x=d.geom_xpos[g]
        row={}
        for c,(tree,match) in views.items():
            ids=np.asarray(tree.query_ball_point(x,m.geom_rbound[g]),dtype=int)
            hit=ids[(((tree.data[ids]-x)@d.geom_xmat[g].reshape(3,3)@n.T+b)<=0).all(axis=1)]
            row[c]=dict(points=len(hit),self_depth_consistent=int(match[hit].sum()))
        counts.append(row)
    totals=[sum(x['points'] for x in row.values()) for row in counts]
    if (totals[0],max(totals),totals[-1])!=(pred['current']['palm'],pred['peak']['palm'],pred['end']['palm']):
        raise ValueError('preview not reproduced')
    first=totals.index(max(totals))
    return dict(first_peak_sample=first,views=counts[first],
                scope='Palm overlap at sampled preview peak. Self-depth consistent within 3 mm at capture may include own robot pixels. Other points unresolved. No clearance or contact verdict.')

class PalmHint:
    def feedback(self,cid,result):
        pred=result.get('prediction')
        if (result.get('status')=='read' and pred and pred.get('end') is not None
                and pred['peak']['palm'] and not self.unknown and not self.readonly
                and not self.log.inflight and not self.diagnostic):
            ref=result['ref']
            rec=self.plans.get(ref)
            if (rec and self.snapshot and rec['snapshot']==self.snapshot['snapshot_id']==result['snapshot']
                    and rec['prediction']==pred and self.check_binding(rec,self.current(),True)):
                start=time.monotonic()
                try:
                    cache=None
                    if getattr(self,'foundation_enabled',False):
                        key=(rec['snapshot'],self.current()['id'])
                        if getattr(self,'_geometry_key',None)!=key:
                            self._geometry_key=key
                            self._geometry={}
                        cache=self._geometry
                        self.event('palm_cache',ref=ref,snapshot=key[0],hit='geometry' in cache)
                    hint=explain(self.arm.run/'actual.xml',self.arm.data,self.paths[ref],pred,cache=cache)
                except (ValueError,KeyError,RuntimeError,IndexError,mj.FatalError) as exc:
                    self.event('palm_hint_missing',ref=ref,error=str(exc))
                else:
                    result=dict(result,palm_sources=hint)
                    self.event('palm_hint',ref=ref,seconds=time.monotonic()-start,detail=hint)
        return super().feedback(cid,result)
