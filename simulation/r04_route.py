"""Optional OSC orientation route. Keeps the authorized, signed end rotation."""
from copy import deepcopy
import math
import numpy as np
from scipy.spatial.transform import Rotation
from r03g2 import Session
from r03g_delegate import absolute
from r03_plan import predict


def bends(start, goal):
    # The two arcs are different rotations to the SAME orientation. Intermediate
    # translation to the requested position follows the existing single-bend mode.
    delta=(goal*start.inv()).as_rotvec()
    theta=np.linalg.norm(delta)
    if theta==0:return []
    return [Rotation.from_rotvec(delta*(a/(2*theta)))*start for a in (theta,theta-2*math.pi)]


def candidates(xml,p,target):
    start=Rotation.from_quat(p['quat'])
    goal=Rotation.from_quat(target['quat'])
    for rot in bends(start,goal):
        mid=dict(target,quat=rot.as_quat().tolist())
        pred=predict(xml,p,p['arm_q'],mid)
        path=np.asarray(pred.pop('joints'))
        row=dict(mid=mid,first=pred,second=None)
        if pred['end'] and not any(pred['peak'].values()):
            # Same initial cloud and self filtering are valid for first leg only.
            # Rank second-leg kinematics without pretending future depth is known.
            from r01_shadow import Static
            s=Static(xml)
            q=path[-1]
            s.d.qpos[:9]=np.r_[q,p["jaw"]]
            s.reset(s.d.qpos.copy())
            count=math.ceil((goal*rot.inv()).magnitude()/.05)
            for u in np.linspace(0,1,count+1)[1:]:
                r=Rotation.from_rotvec(u*(goal*rot.inv()).as_rotvec())*rot
                j,e,t=s.ik(q,(np.asarray(target['xyz']),r))
                if e>1 or t>.01 or np.max(np.abs(j-q))>.3:break
                q=j
            else:row['second']=dict(ik=True,final_q=q.tolist())
        yield row


class Route(Session):
    @property
    def model_tools(self):
        items=deepcopy(super().model_tools)
        for item in items:
            f=item['function']
            if f['name']=='follow_plan':
                f['parameters']['properties']['route']['enum'].append('rotation')
                f['description']+=' Auto may also search rotation arcs if position bends fail before execution. Optional route=rotation with ref alone: empty hand, sample both rotation arcs via an intermediate attitude at goal XYZ, reobserve before final orientation. Useful if direct IK incomplete. Partial movement possible.'
        return items

    def follow(self,a,invoke):
        if a.get('route')=='auto':
            before=self.current()
            called=[]
            def tracked(name,args):
                called.append(name)
                return invoke(name,args)
            try:
                return super().follow(a,tracked)
            except ValueError as exc:
                after=self.current()
                if (str(exc)!='no sampled clear route found; other paths unknown' or called or
                    self.unknown or after['locked'] or
                    any(before[k]!=after[k] for k in ('id','steps'))):
                    raise
                self.event('delegate_search',ref=a.get('ref'),position_result=str(exc),
                           rotation_requested=True,executed=False)
                return self.rotation(dict(a,route='rotation'),invoke)
        if a.get('route')!='rotation':return super().follow(a,invoke)
        return self.rotation(a,invoke)

    def rotation(self,a,invoke):
        if set(a)!={'ref','route'} or type(a['ref'])!=str or a['ref'] not in self.plans:
            raise ValueError('route arguments')
        plan=self.plans[a['ref']]
        x=self.current()
        if not self.check_binding(plan,x,bool(self.snapshot and plan['snapshot']==self.snapshot['snapshot_id'])):
            raise ValueError('stale plan')
        cmd=self.prepare_motion('move',plan['args'],x)[1]
        if cmd!=plan['prediction']['target'] or x['contact_checks']['empty'] is not True:
            raise ValueError('changed goal or hand not confirmed empty')
        rows=list(candidates(self.arm.run/'actual.xml',self.arm.data,cmd))
        self.event('rotation_routes',ref=a['ref'],rows=rows,goal=cmd)
        pick=next((r for r in rows if r['second']),None)
        if pick is None:raise ValueError('no complete sampled bend; direct and other commands remain available')
        r=invoke('move',absolute(pick['mid']))
        if r['status']!='motion_completed':return r
        obs=invoke('observe',{})
        if obs['status'] not in ('observation','read'):return obs
        if self.current()['contact_checks']['empty'] is not True:raise ValueError('hand changed after bend')
        new=invoke('preview_move',absolute(cmd))
        if new['status']!='read':return new
        pred=new['prediction']
        if not pred['end'] or any(pred['peak'].values()):
            raise ValueError('bend executed; refreshed final path unresolved')
        return invoke('execute_plan',dict(ref=new['ref']))
