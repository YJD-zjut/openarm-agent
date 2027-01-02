"""Extra simulation-only grasp proposals on an unchanged, exhausted query.

Keep KDL/OMPL inside the inherited query, separate from the physical writer.
Only the selected preview can cause a waypoint to be used, via Sim.dispatch.
"""
import numpy as np
from backend import uid
from rua_r08m.foundation.native import query_state
from rua_r08m.foundation.upstream import Chain,connect


def rotations(item):
    # Rotate about a visible patch's normal, check required projected jaw span.
    # 0.1 rad is the GenerateGraspPose default. Existing aligned family goes first.
    a,b=item['span']
    for k in range(1,8):
        for sign in (1,-1):
            for base in (0,90,-90,-180):
                yaw=base+np.rad2deg(sign*k*.1)
                r=np.deg2rad(yaw)
                width=a*abs(np.sin(r))+b*abs(np.cos(r))
                if .036<=width<=.078:
                    yield float(yaw)


def empty(s):
    return (not s.locked and s.planner.payload is None and s.planner.allowed is None
            and s.d.qpos[16]>=.038 and s.d.ctrl[15]==s.m.actuator_ctrlrange[15,1])


def checked(s,path,u):
    """Check all sampled edges again with the original planner, including both ends."""
    path=np.asarray(path,dtype=float)
    if (path.ndim!=2 or path.shape[1]!=7 or len(path)<3 or not np.isfinite(path).all()
            or not np.array_equal(path[0],s.d.qpos[9:16]) or not np.array_equal(path[-1],u)
            or (path<s.m.jnt_range[9:16,0]).any() or (path>s.m.jnt_range[9:16,1]).any()
            or s.planner.check(s.d,path)):
        raise ValueError('invalid_entry_route')
    return path


class Routed:
    _blocked=None
    rotate=False

    def _preview_search(self,*args,**kw):
        return super()._preview_search(*args,blocked=self._blocked,**kw)

    def prepare_grasp_preview(self,*args,**kw):
        search=super().prepare_grasp_preview
        # Same scope as Fill. Neither a requested budget nor a refusal other
        # than a fully exhausted, unmutated visible query permits more work.
        if (args or set(kw)-{'item','alternatives','destination'} or
                kw.get('alternatives') is not True or kw.get('item') is None):
            return search(*args,**kw)
        if self._blocked is not None:
            raise RuntimeError('nested preview')
        start=query_state(self)
        offset=len(self.candidates)
        blocked=self._blocked=[]
        try:
            return search(**kw)
        except ValueError as exc:
            if (str(exc)!='candidate_search_exhausted' or not self.snap or not empty(self)
                    or self.plans or self.view_plans or query_state(self)!=start):
                raise
            tried=self.candidates[offset:]
            if not tried or any(x['snapshot_id']!=self.snap or not x['rejected'] for x in tried):
                raise
        finally:
            self._blocked=None
        self.current(start[0])
        item=kw['item']
        dest=kw.get('destination')
        rows=self.routes(blocked,item,dest)
        if rows:
            result=dict(options=rows,executed=False)
        elif self.rotate:
            result=self.supplemental(item,dest)
            for row in result['options']:
                row['orientation_source']='supplemental_projected_width'
        else:
            raise ValueError('candidate_search_exhausted')
        if not empty(self) or query_state(self)!=start:
            raise RuntimeError('entry search changed live state')
        self.current(start[0])
        return result

    def supplemental(self,item,dest):
        return self._preview_search(None,90,item,True,dest,proposals=Chain(self.m).solutions,
                                    angles=rotations(item))

    def routes(self,blocked,item,dest):
        q0=self.d.qpos[9:16].copy()
        out=[]
        done=set()
        for i,u,view,q,center in blocked:
            direct=self.candidates[i]
            yaw=direct['yaw_deg']
            if yaw in done:
                continue
            # A new entry must not excuse a collision on the local operation.
            if self.planner.check(self.d,[u,view,q,u]):
                direct['entry_search']='local_sweep_blocked'
                continue
            trial=connect(self.planner,self.d,q0,u)
            direct['entry_search']=trial
            if trial['status']!='ompl_exact':
                continue
            path=checked(self,trial['path'],u)
            key=uid()
            row=dict(preview_id=key,yaw_deg=yaw,entry_planner='RRTConnect',
                     approach_segments=len(path)-1,
                     joint_travel_rad=float(np.linalg.norm(np.diff(path,axis=0),axis=1).sum()))
            if dest is not None:
                row['nominal_transport']=self.lookahead(u,dest,item)
            self.plans[key]=(self.snap,u,q,center,path.copy())
            if view is not u:
                self.view_plans[key]=view
            trial['preview_id']=key
            out.append(row)
            done.add(yaw)
        return out

    def enter_waypoints(self,path,u):
        if not self.active or not empty(self):
            raise ValueError('ineligible_entry_route')
        path=checked(self,path,u)
        self.ops[-1]['entry_route']=dict(path=path.tolist(),planner='RRTConnect')
        for via in path[1:-1]:
            # Normal Ruckig, live sweep, optical feedback and interrupt path
            # at each leg. Sim.dispatch owns the last leg and the new image.
            self.move(via,.044,'approach')


_OMITTED=object()


class Framed(Routed):
    rotate=True
    survey=False

    def preview(self,snapshot_id,view,index,destination=None,fit_wrist=_OMITTED):
        # When omitted, the inherited searches keep their original default.
        # Only additional angles can propose an extra wrist inspection.
        self.survey=fit_wrist is _OMITTED
        try:
            return super().preview(snapshot_id,view,index,destination,
                                   fit_wrist=False if self.survey else fit_wrist)
        finally:
            self.survey=False

    def supplemental(self,item,dest):
        original=self.cfg
        try:
            if self.survey:
                self.cfg=dict(original,predict09=True,learn09=False)
            return super().supplemental(item,dest)
        finally:
            self.cfg=original


def flexible(build,*,feedback=False):
    from .release_contact import ContactReview
    from .retreat import HandExit
    class Combined(HandExit,ContactReview,Framed,build.sim_class):
        if feedback:
            from .packet import save
            save_feedback_packet=staticmethod(save)
            del save
    class Pilot(build):
        sim_class=Combined
        def setup(self):
            cfg,tools,task,limit=super().setup()
            methods=getattr(self,'methods',tools)
            method,=[x['function'] for x in methods if x['function']['name']=='prepare_grasp_preview']
            props=method['parameters']['properties']
            props['fit_wrist']=dict(type='boolean',description=
                '可选额外腕部取景。省略时仅补充偏航尝试取景。false关闭。选中预览包含所示取景和绕行段。')
            return cfg,tools,task,limit
    return Pilot
