"""Describe a compiled body without copying control ranges across embodiments."""
import numpy as np

def describe_mujoco(model,body_id,tcp_name,frame,source):
    if not all(isinstance(v,str) and v for v in (body_id,tcp_name,frame,source)):raise ValueError('profile_identity')
    tcp=model.body(tcp_name)
    joints=[]
    for i in range(model.njnt):
        kind=int(model.jnt_type[i]);j=model.joint(i)
        joints.append(dict(name=j.name,type={0:'free',1:'ball',2:'slide',3:'hinge'}[kind],position_units='m' if kind==2 else 'rad' if kind==3 else 'mixed',limits=model.jnt_range[i].tolist() if model.jnt_limited[i] else None))
    return dict(body_id=body_id,source=source,world_frame=frame,tcp_body=tcp.name,joints=joints,control_authority=False,execution_verified=False,uncertainty='model structure, not physical range validation, controller semantics or cross-body policy transfer')
