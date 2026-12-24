"""OpenArm simulation candidate. Reuse the production-isolated route checker on scratch data."""
import numpy as np
from scipy.optimize import minimize
from agent import spec
from backend import table,axes,half
from plan import Planner,PADS,fk,Rot,mj
from transport08 import routes

def geometry(s):
    # Points anywhere on adjacent hinge axes are joined by a rigid link.
    # Any chosen offsets give an upper bound; optimizer success is unnecessary.
    if not np.all(s.m.jnt_type[9:16]==mj.mjtJoint.mjJNT_HINGE):
        raise ValueError('unsupported_chain')
    a=s.d.xanchor[9:16]
    v=s.d.xaxis[9:16]
    length=lambda p:np.linalg.norm(np.diff(p,axis=0),axis=1).sum()
    t=minimize(lambda x:length(a+x[:,None]*v),np.zeros(7),method='Powell').x
    chain=a+t[:,None]*v
    T=fk(s.d)
    offset=T[:3,:3].T@(chain[-1]-T[:3,3])
    surface=table+axes[:,2]*half[2]
    corners=[(surface+i*half[0]*axes[:,0]+j*half[1]*axes[:,1]).tolist()
             for i,j in [(-1,-1),(-1,1),(1,1),(1,-1)]]
    return dict(frame='base',units='m',table_top_corners=corners,current_tcp=T[:3,3].tolist(),
                shoulder_axis_point=chain[0].tolist(),wrist_axis_point_in_tcp=offset.tolist(),
                shoulder_to_wrist_upper_bound=float(length(chain)),
                source='Compiled OpenArm hinge chain, FK and static tabletop. Center inside does not ensure footprint support. Reach bound is necessary only, not a goal or a clearance check.')

def point_scope(s,x,y):
    g=geometry(s)
    xy=np.array([x,y])
    surface=table+axes[:,2]*half[2]
    z=surface[2]-np.dot(axes[:2,2],xy-surface[:2])/axes[2,2]
    local=axes.T@(np.r_[xy,z]-table)
    h=getattr(s,'grasp_height',.05)
    low=getattr(s,'lower_tcp_above_table',None)
    heights=[z+h+.071,z+(h-.01055 if low is None else low)]
    R=fk(s.d)[:3,:3]
    w=np.array(g['wrist_axis_point_in_tcp'])
    # Bound all base-Z yaw rotations without discretizing them.
    offset=R@w
    shoulder=np.array(g['shoulder_axis_point'])
    horizontal=abs(np.linalg.norm(xy-shoulder[:2])-np.linalg.norm(offset[:2]))
    required=np.hypot(horizontal,np.array(heights)+offset[2]-shoulder[2])
    return dict(**g,requested_xy=xy.tolist(),table_edge_margins_xy=(half[:2]-abs(local[:2])).tolist(),
                high_low_tcp_z=heights,high_low_min_wrist_distance=required.tolist(),
                height_parameter_m=h,height_source='stored grasp parameter' if hasattr(s,'grasp_height') else 'legacy default',
                scope='Minimum shoulder-wrist distances over base-Z yaw at the two nominal heights. Compare with upper bound. Other poses not tested.'),z

def preview(s,snapshot_id,x_m,y_m):
    s.current(snapshot_id)
    if not all(type(x) in (float,int) and np.isfinite(x) for x in (x_m,y_m)):
        raise ValueError('finite_base_xy_required')
    if s.locked or s.planner.payload is None or not PADS<=s.touch():
        raise ValueError('placement_precondition')
    if not s.cfg.get('free_yaw08') or s.cfg.get('hybrid11'):
        raise ValueError('preview_unsupported_planner')
    T=fk(s.d)
    if np.dot(T[:3,2],axes[:,2])>-.999:
        raise ValueError('unsupported_orientation')
    metrics,z=point_scope(s,x_m,y_m)
    p=Planner(s.m)
    p.explain_sweep=True
    p.allowed,p.payload,p.clearance=s.planner.allowed,s.planner.payload,s.planner.clearance
    log=[]
    route=routes(s.m,s.d,T[:3,:3],np.array([x_m,y_m]),z,s.d.qpos[9:16].copy(),p,log,
                 getattr(s,'grasp_height',.05),lower_tcp_above_table=getattr(s,'lower_tcp_above_table',None))
    return dict(snapshot_id=snapshot_id,operation_number=len(s.ops),sim_s=float(s.d.time),
                geometry=metrics,nominal_route_found=route is not None,checks=log,
                executed=False,dispatch_authorization=None,
                limitation='Original local IK and collision sweeps with rigid registered payload. No dynamics, grip, support or release guarantee; actual dispatch rechecks independently.')

class PlacementPreview:
    def started(self, sim):
        result=super().started(sim)
        sim.planner.explain_sweep=True
        return result

    def setup(self):
        cfg,api,prompt,budget=super().setup()
        api.append(spec('check_placement','只读试算自己选的 Base 桌面 XY 米坐标。持物时用当前快照检查搬运、下放和撤手的名义路线，不移动、不释放、不消耗快照。返回桌沿余量与腕点几何上界。可选，非动作前提。',
            dict(snapshot_id=dict(type='string'),x_m=dict(type='number'),y_m=dict(type='number')),
            ['snapshot_id','x_m','y_m']))
        return cfg,api,prompt,budget

    def call(self,sim,name,args,events):
        if name=='check_placement':
            try:return preview(sim,**args)
            except (ValueError,TypeError) as exc:return dict(error=str(exc)[:160],executed=False)
        result=super().call(sim,name,args,events)
        if isinstance(result,dict) and name=='get_robot_snapshot' and sim.planner.payload is not None:
            result=dict(result,placement_geometry=geometry(sim))
        if (isinstance(result,dict) and name=='place_on_support' and
                result.get('reason')=='bounded_transport_search_failed' and not result.get('partial')):
            result=dict(result,placement_geometry=point_scope(sim,args['x_m'],args['y_m'])[0])
        return result
