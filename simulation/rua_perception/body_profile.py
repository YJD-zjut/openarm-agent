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
    """Decode a time-bound R01 Panda receipt. Native time is available on move in window46.

    Gripper receipts need a separately verified same-execution effect timestamp
    (r03d_profile.join). Never infer this from body.time alone.
    """
    if receipt.get('revision')!='panda-bound-2':
        raise ValueError('wrong_panda_revision')
    b=receipt['body']
    if 'measured_time' not in receipt:
        raise ValueError('needs_matched_effect_time')
    execution=receipt.get('execution')
    operation=receipt.get('operation_number')
    if not isinstance(execution,str) or '/' not in execution or type(operation) is not int:
        raise ValueError('execution_identity')
    # r01_session.current constructs id from session id and actual operation number.
    session,seq=execution.split('/',1)
    if not session or not seq.isdecimal() or b.get('id')!=session+str(operation):
        raise ValueError('body_execution_mismatch')
    if b.get('status')!='confirmed' or receipt.get('status') not in ('motion_completed','partial','interrupted'):
        raise ValueError('unknown_execution')
    if b.get('steps')!=receipt.get('steps') or not np.isfinite(b['time']) or b['time']!=receipt['measured_time']:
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
