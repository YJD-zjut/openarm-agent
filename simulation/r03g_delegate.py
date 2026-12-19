"""Isolated Panda OSC delegation. Observed points only, no object ids/poses."""
from copy import deepcopy
import math
import numpy as np
import mujoco as mj
from scipy.spatial import ConvexHull,cKDTree
from r01_shadow import Static
from r01_api import vec
from r03_plan import visible_clouds
from r03g_motion import Extended
from r01_d046 import residual

def bounds(a):
    lo=vec(a['min_tcp_m'],3)
    hi=vec(a['max_tcp_m'],3)
    if not np.all(np.asarray(lo)<hi):raise ValueError('invalid payload bounds')
    return np.array(lo),np.array(hi)

def inside(pts,x,R,lo,hi):
    local=(pts-x)@R
    return ((local>=lo)&(local<=hi)).all(axis=1)

def geometry(s):
    # Same convex planes as r01_shadow_check.hand, including arm links.
    m=s.m
    for g,b in enumerate(m.geom_bodyid):
        if b not in s.robot or not (m.geom_contype[g] or m.geom_conaffinity[g]):continue
        if m.geom_type[g]==mj.mjtGeom.mjGEOM_BOX:
            yield g,np.vstack([np.eye(3),-np.eye(3)]),-np.tile(m.geom_size[g],2)
        elif m.geom_type[g]==mj.mjtGeom.mjGEOM_MESH:
            j=m.geom_dataid[g]
            i=m.mesh_vertadr[j]
            h=ConvexHull(m.mesh_vert[i:i+m.mesh_vertnum[j]]).equations
            yield g,h[:,:3],h[:,3]
        else:raise ValueError('unmodelled link geometry')

def swept(tree,p0,p1,size):
    # Linear interpolation of centers + shortest-arc orientation. A point on a
    # corner arc differs from the chord by at most radius * (1-cos(theta/2)).
    # This bounds this Cartesian model only, not the actual OSC path.
    from itertools import product
    x,r=p0
    y,t=p1
    radius=np.linalg.norm(size)
    pad=radius*(1-math.cos((r.inv()*t).magnitude()/2))
    corners=np.array(list(product((-1,1),repeat=3)))*size
    vertices=np.vstack((x+r.apply(corners),y+t.apply(corners)))
    hull=ConvexHull(vertices).equations
    near=tree.data[tree.query_ball_point((x+y)/2,radius+np.linalg.norm(x-y)/2+pad)]
    count=int(np.sum((near@hull[:,:3].T+hull[:,3]<=pad).all(axis=1)))
    return count,float(vertices[:,2].min()-pad)

def scan(xml,data,path,lo,hi,surface,*,continuous=False,unbound=False,associate=False,previous_view=None):
    s=Static(xml)
    m,d=s.m,s.d
    if len(path)<1 or not np.array_equal(path[0],data['arm_q']):raise ValueError('path root')
    d.qpos[:7]=path[0]
    d.qpos[7:9]=data['jaw']
    s.reset(d.qpos.copy())
    from r03g2_sweep import pixel_clouds
    pts=np.vstack(list((pixel_clouds if associate else visible_clouds)(s,data).values()))
    if not len(pts):raise ValueError('no visible depth')
    x,r=s.fk(path[0])
    assumed=inside(pts,x,r.as_matrix(),lo,hi)
    if unbound:
        # No verified association: a user box is not a segmentation mask.
        # Keep the points for screening, even at the cost of false alarms.
        assumed[:]=False
    if associate:
        from r03g2_sweep import attached,sweep_links
        if not unbound:raise ValueError("association requires conservative fallback")
        assumed=attached(m,d,pts,x,r,lo,hi,previous_view,data)
        last_links={}
    # Exclusion conditional on a rigid, correctly specified load; never clear
    # the support plane, never exclude additional points as the proxy moves.
    tree=cKDTree(pts[~assumed])
    shapes=list(geometry(s))
    center=(lo+hi)/2
    size=(hi-lo)/2
    rows=[]
    previous=None
    for q in path:
        x,r=s.fk(q)
        R=r.as_matrix()
        mj.mj_fwdPosition(m,d)
        self_hit=any(all(m.geom_bodyid[g] in s.robot for g in c.geom) for c in d.contact)
        hits={}
        for g,n,b in shapes:
            p=d.geom_xpos[g]
            near=tree.data[tree.query_ball_point(p,m.geom_rbound[g])]
            count=int(np.sum((((near-p)@d.geom_xmat[g].reshape(3,3))@n.T+b<=0).all(axis=1)))
            if count:hits[str(g)]=count
        pos=x+R@center
        near=tree.data[tree.query_ball_point(pos,np.linalg.norm(size))]
        rows.append(dict(link_hits=hits,self_hit=self_hit,payload=int(inside(near,x,R,lo,hi).sum()),
                         table_gap_m=float(pos[2]-abs(R[2])@size-surface)))
        if associate:
            links,last_links=sweep_links(tree,m,d,shapes,last_links)
            rows[-1]['link_sweep']=links
        if continuous and previous is not None:
            n,z=swept(tree,previous,(pos,r),size)
            rows[-1].update(swept=n,low=z-surface)
        previous=(pos,r)
    clear=all(not (a['link_hits'] or a['self_hit'] or a['payload'] or a['table_gap_m']<=0) for a in rows)
    if continuous:
        # Only an existing finger overlap that disappears on departure can
        # be reported separately. Do not exempt new points or palm/arm.
        start=rows[0]
        separating=all('finger' in m.body(m.geom_bodyid[int(g)]).name for g in start['link_hits'])
        clear=bool(tree.n and len(rows)>1 and separating and not start['self_hit']
             and start['table_gap_m']>0 and all(not (r['link_hits'] or r['self_hit'] or r['payload']
             or r['swept'] or r['low']<=0) for r in rows[1:]))
    if associate:
        clear=bool(clear and assumed.any() and not any(row['link_sweep'] for row in rows))
    return dict(rows=rows,clear=clear,geoms=len(shapes),observed=len(pts),excluded=int(assumed.sum()))

def loaded(state):
    c=state['contact_checks']
    return state['status']=='confirmed' and not state['locked'] and not c['empty'] and c['opposed_recent'] and not c['supported']

def absolute(target):
    a=dict(frame='world',xyz_m=target['xyz'],orientation=dict(quat_xyzw=target['quat']))
    if 'motion_criteria' in target:a['motion_criteria']=target['motion_criteria']
    if 'continuation' in target:a['continuation']=target['continuation']
    return a

def track(s,cmd,invoke):
    # No relative delta applied twice. Return even transferable receipts to
    # the caller if translation stalls, angle grows, or load status changes.
    while True:
        x=s.current()
        if s.unknown or x['locked'] or x['status']!='confirmed' or not x['contact_checks']['empty']:
            raise ValueError('empty confirmed hand required')
        start=residual(cmd,x)
        r=invoke('move',absolute(cmd))
        if r['status']!='partial' or r.get('permission')!='new_check' or s.unknown:return r
        if r['resolved']!=cmd or r['body']['id']!=s.current()['id']:return r
        end=residual(cmd,r['body'])
        if getattr(s,'g2',False) is True:
            from r03g2_motion import progress
            if not progress(cmd,start,end):return r
            continue
        if not (np.linalg.norm(end['target_minus_actual_world_m'])<np.linalg.norm(start['target_minus_actual_world_m'])
                and end['rotation_error_rad']<=start['rotation_error_rad']):return r

class Delegate(Extended):
    swept=False
    @property
    def model_tools(self):
        tools=deepcopy(super().model_tools)
        for t in tools:
            f=t['function']
            if f['name']=='follow_plan':
                props=f['parameters']['properties']
                f['description']=f['description'].replace('Empty hand only.', 'Segments mode requires empty hand.').replace('same final goal/yaw','same final goal and orientation')
                props['route']['enum']+=['track','carry']
                for k in ['min_tcp_m','max_tcp_m']:
                    props[k]=dict(type='array',minItems=3,maxItems=3,items=dict(type='number'))
                f['description']+=' Alternatively ref plus route=track continues an empty-hand goal after transferable partial progress. For an airborne load use ref plus route=carry and min_tcp_m,max_tcp_m (estimated rigid box opposite corners in current TCP metres). Carry screens a sampled direct path against observed depth, arm, self and support plane. Assumes contents of initial box move together. Unobserved geometry, slip, actual OSC path unknown. No grasp or release.'
        return tools

    def follow(self,a,invoke):
        route=a.get('route')
        if route not in ('track','carry') and 'segments' not in a:return super().follow(a,invoke)
        keys={'ref','route'} if route=='track' else {'ref','segments'} if route is None else {'ref','route','min_tcp_m','max_tcp_m'}
        if set(a)!=keys or type(a['ref'])!=str or a['ref'] not in self.plans:raise ValueError('route arguments')
        rec=self.plans[a['ref']]
        x=self.current()
        if not self.check_binding(rec,x,bool(self.snapshot and rec['snapshot']==self.snapshot['snapshot_id'])):
            raise ValueError('stale plan')
        cmd=self.prepare_motion('move',rec['args'],x)[1]
        pred=rec['prediction']
        if cmd!=pred['target'] or not pred['end']:raise ValueError('incomplete or changed plan')
        if route=='track':return track(self,cmd,invoke)
        path=self.paths[a['ref']]
        if route=='carry':
            if not loaded(x):raise ValueError('airborne opposed load required')
            lo,hi=bounds(a)
            report=scan(self.arm.run/'actual.xml',self.arm.data,path,lo,hi,x['surface'],continuous=self.swept,unbound=getattr(self,"g2",False),associate=getattr(self,"g2",False),previous_view=getattr(self,"load_background",None))
            self.event('payload_check',ref=a['ref'],bounds=a,report=report,
                       background=getattr(self,'background_id',None))
            if not report['clear']:raise ValueError('predicted overlap, inspect preview')
            return invoke('execute_plan',dict(ref=a['ref']))
        n=a['segments']
        if type(n)!=int or not 1<=n<len(path):raise ValueError('invalid segments')
        fk=Static(self.arm.run/'actual.xml')
        fk.d.qpos[7:9]=self.arm.data['jaw']
        fk.reset(fk.d.qpos.copy())
        for i in range(1,n+1):
            if not self.current()['contact_checks']['empty']:raise ValueError('segments require empty hand')
            j=round(i*(len(path)-1)/n)
            p,R=fk.fk(path[j])
            goal=cmd if i==n else dict(cmd,xyz=p.tolist(),quat=R.as_quat().tolist())
            r=invoke('move',absolute(goal))
            if r['status']!='motion_completed':return r
        return r


class Sweep(Delegate):
    # Development only. Keep original sampled control for paired comparison.
    swept=True
