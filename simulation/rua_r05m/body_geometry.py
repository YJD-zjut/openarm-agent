"""Optional Self query using the existing MuJoCo body geometry, never World truth.

Monitor adapter of mj_forward/mj_geomDistance. No new controller, motion policy,
contact authorization, object dimensions or task evaluator. A copied MjData is
used for counterfactual finger settings; actual simulation time never advances.
"""
import hashlib
from pathlib import Path
import numpy as np
import mujoco as mj
from agent import spec
from plan import fk
from rua_r05m.semantic_view import SemanticView


def query(sim):
    m=sim.m
    source_qpos=sim.d.qpos.copy()
    copy=mj.MjData(m)
    copy.qpos[:]=source_qpos
    mj.mj_forward(m,copy)
    T=fk(copy)
    ids=[m.geom('openarm_right_'+s+'_finger_collision').id for s in ('left','right')]
    joints=[m.joint('openarm_right_finger_joint'+str(i)).id for i in (1,2)]
    addresses=[int(m.jnt_qposadr[i])for i in joints]
    def separation():
        closest=np.zeros(6)
        distance=mj.mj_geomDistance(m,copy,*ids,1.,closest)
        return dict(collision_geometry_min_distance_m=float(distance),
                    closest_points_base_m=closest.reshape(2,3).tolist())
    gravity=np.asarray(m.opt.gravity,dtype=float)
    if gravity.shape!=(3,) or not np.isfinite(gravity).all():
        raise ValueError("invalid model gravity")
    norm=float(np.linalg.norm(gravity))
    up=None if norm==0 else (-gravity/norm).tolist()
    actual=separation()
    references=[]
    # Existing native interface targets only; no new numeric action parameter.
    for label,slide in [('original_open_reference',.044),('original_close_reference',.012)]:
        copy.qpos[:]=source_qpos
        copy.qpos[addresses]=slide
        mj.mj_forward(m,copy)
        references.append(dict(label=label,single_slide_m=slide,**separation()))
    return dict(run_id=sim.run.name,sim_s=float(sim.d.time),operation_number=len(sim.ops),
        frame='base',length_unit='m',source='current simulation encoder qpos + current collision model',
        TCP=dict(T_base_tcp=T.tolist(),axes_in_base={name:T[:3,i].tolist()for i,name in enumerate('xyz')},
                 semantics='TCP +Z points toward fingers; opposed fingers open along local Y.'),
        physical_reference=dict(gravity_base_m_s2=gravity.tolist(),
            up_from_gravity_base=up,
            source='Current isolated simulation model opt.gravity; world axes coincide with this native base frame.',
            meaning='Up is opposite gravity when nonzero, not image up or a TCP axis. A coordinate sign alone is not a physical direction.',
            scope='Known simulator force-field configuration, not an estimated support-plane normal, new sensor sample or target property. Zero gravity leaves up unknown.'),
        current_fingers=dict(single_slides_m=source_qpos[addresses].tolist(),**actual),
        joint_slide_limits_m=m.jnt_range[joints].tolist(),
        interface_references=references,
        reference_scope='Original native open(.044)/close(.012) settings on a copied state only. Joint range is not an expanded tool action or permission. Contact, tracking, deformation and actual commanded endpoints may differ.',
        geometry_scope='Minimum distance between collision geoms, not a complete usable jaw aperture, object fit, grasp feasibility, contact state, force, carrying or safety certificate.',
        source_code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        physical_time_advanced=False,executed=False,dispatch_authorization=None)


class BodyGeometryView(SemanticView):
    def setup(self):
        cfg,tools,prompt,budget=super().setup()
        tools.append(spec('body_geometry','可选只读身体几何：当前TCP轴/重力及向上参考/指间碰撞几何距离/原接口开闭参考和关节范围。不是有效夹持开口、物体适配或许可，不移动。'))
        return cfg,tools,prompt,budget
    def call(self,sim,name,args,events):
        if name!='body_geometry':return super().call(sim,name,args,events)
        if args:raise ValueError('body_geometry takes no arguments')
        return query(sim)
