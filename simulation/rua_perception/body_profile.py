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


def panda_receipt(receipt):
    """Map only actual agent-visible Panda telemetry; do not invent site orientation."""
    if receipt.get('revision')!='panda-bound-2':
        raise ValueError('wrong_panda_revision')
    b=receipt['body']
    if b['time']!=receipt['measured_time'] or not receipt.get('execution'):
        raise ValueError('receipt_identity')
    if np.shape(b['measured_joint_velocity_rad_s'])!=(7,) or not np.isfinite(b['gap_m']):
        raise ValueError('panda_channels')
    return dict(body_id='panda-bound-2',state_id=b['id'],frame='world',time_s=b['time'],
                tcp_m=b['eef'],quat_xyzw=None,tool_body_quat_xyzw=b['quat'],
                velocity_m_s=b['grip_site_velocity_world_m_s'],
                joint_velocity_rad_s=b['measured_joint_velocity_rad_s'],
                gripper=dict(gap_m=b['gap_m'],contact_checks=b['contact_checks']),
                execution=receipt['execution'],velocity_source=b['velocity_source'],
                limits=b['motion_capabilities'],locked=b['locked'],control_authority=False,
                timing='reported body clock; EEF sample alignment independently required')


def openarm_sample(sample):
    """OpenArm V1 named joint slides are not a Panda gap sensor."""
    b=sample['measurement']
    if b.get('body_id')!='openarm_v1_sim' or b.get('frame')!='base':
        raise ValueError('wrong_openarm_frame')
    j=b['joints']
    if len(set(j['name']))!=len(j['name']):
        raise ValueError('duplicate_joint')
    q=dict(zip(j['name'],j['position'],strict=True))
    slides=[q[f'openarm_right_finger_joint{i}'] for i in (1,2)]
    if slides!=b['finger_slides_m'] or not np.isfinite(slides).all():
        raise ValueError('slide_binding')
    return dict(**b,gripper=dict(slides_m=slides,gap_m=None),control_authority=False)
