#!/usr/bin/env python3
"""Offline IK preview of a top-down air motion; never sends actuator commands."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from jog_tcp_target import sanitize_python_path
sanitize_python_path()
sys.path.insert(0,str(ROOT/'src'))
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation, Slerp
import yaml
from controllers.serial_chain_kinematics import SerialChainKinematics, _xyz_rpy_transform, _axis_angle_transform
from alignment.grasp_reference import read_state, check_static
from planning.standard_top_down_grasp import fixed_rotation
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--compact-work-segment',action='store_true',
                        help='Preview only a low working segment with a near-horizontal upper arm; approach is not planned')
    parser.add_argument('--typing-posture',action='store_true',
                        help='Upper arm down, forearm forward/horizontal; table-free work preview only')
    args=parser.parse_args()
    if args.compact_work_segment and args.typing_posture:
        parser.error('Select only one posture preview')
    if args.output.exists():
        parser.error('Output exists; choose a new filename')
    cfg=yaml.safe_load((ROOT/'config/local_cube_grasp_mvp.yaml').read_text())
    states=[]
    for _ in range(7):
        states.append(read_state(Path(cfg['state_file'])))
        time.sleep(.05)
    check_static(states,cfg)
    model=ROOT/'generated/v10_bimanual_stock_gravity.urdf'
    kin=SerialChainKinematics.from_urdf_file(model,'right')
    q=np.array([states[-1]['joints_rad'][f'joint_{i}'] for i in range(1,8)])
    initial=q.copy();current=kin.forward(q)
    historical=yaml.safe_load((ROOT/'config/calibration.yaml').read_text())['eye_to_hand']
    R=fixed_rotation([0,0,1],[0,1,0],-90 if args.typing_posture else 45)
    target_xy=np.array([.18,-.22])
    safe_z=max(.52,float(current[2,3]))
    targets=[]
    T=current.copy();T[2,3]=safe_z;targets.append(('lift_current_orientation',T.copy(),8.))
    T[:2,3]=target_xy;targets.append(('translate_high_current_orientation',T.copy(),8.))
    T[:3,:3]=R;targets.append(('orient_down_at_height',T.copy(),12.))
    T[2,3]=.48;targets.append(('observation',T.copy(),5.))
    T[2,3]=.44;targets.append(('pregrasp_air',T.copy(),5.))
    T[2,3]=.40;targets.append(('lower_air_stop_not_grasp',T.copy(),5.))
    T[2,3]=.48;targets.append(('lift_air',T.copy(),7.))
    low,high=kin.lower_bounds+.06,kin.upper_bounds-.06
    if np.any(q<low) or np.any(q>high):
        raise ValueError('Current state lacks joint margin for this preview')
    fixed=[_xyz_rpy_transform(list(j.origin.xyz) if j.origin else [0,0,0],
                             list(j.origin.rpy) if j.origin else [0,0,0]) for j in kin.chain]
    def arm_vectors(v):
        transform=np.eye(4);positions={};index=0
        for joint,F in zip(kin.chain,fixed):
            transform=transform@F
            if joint.name in kin.joint_names:
                transform=transform@_axis_angle_transform(joint.axis,v[index]);index+=1
            if joint.child in ('openarm_right_link2','openarm_right_link4','openarm_right_link6'):
                positions[joint.child]=transform[:3,3].copy()
        return (positions['openarm_right_link4']-positions['openarm_right_link2'],
                positions['openarm_right_link6']-positions['openarm_right_link4'])
    def upper_arm_angle(v):
        upper,_=arm_vectors(v)
        return float(np.arctan2(upper[2],np.linalg.norm(upper[:2])))
    if args.typing_posture:
        seed=np.clip(np.array([-.11,-.114,.15,1.51,-.12,.14,-1.38]),low,high)
        def typing_residual(v):
            actual=kin.forward(v);upper,fore=arm_vectors(v)
            return np.r_[5*Rotation.from_matrix(R.T@actual[:3,:3]).as_rotvec(),
                         2*(upper/np.linalg.norm(upper)-[0,0,-1]),
                         2*(fore/np.linalg.norm(fore)-[1,0,0]),.001*(v-seed)]
        fit=least_squares(typing_residual,seed,bounds=(low,high),max_nfev=400)
        if not fit.success:raise ValueError('Typing posture IK did not converge')
        q=fit.x;natural=kin.forward(q)
        targets=[]
        for name,dz,seconds in [('observation_air',.02,4.),('pregrasp_air',.01,4.),
                               ('natural_typing_pose_air',0.,4.),('lift_air',.02,5.)]:
            T=natural.copy();T[:3,:3]=R;T[2,3]+=dz;targets.append((name,T,seconds))
    if args.compact_work_segment:
        observation=np.eye(4);observation[:3,:3]=R;observation[:3,3]=[.25,-.22,.42]
        seeds=[q]
        prior=ROOT/'logs/20261016_top_down_air_preview_01.json'
        if prior.exists():
            seeds.insert(0,np.array(json.loads(prior.read_text())['segments'][-1]['points'][-1]['positions_rad']))
        candidates=[]
        for seed in seeds:
            def posture_residual(v):
                actual=kin.forward(v)
                return np.r_[50*(actual[:3,3]-observation[:3,3]),
                    3*Rotation.from_matrix(R.T@actual[:3,:3]).as_rotvec(),
                    .6*upper_arm_angle(v),.001*(v-seed)]
            fit=least_squares(posture_residual,seed,bounds=(low,high),max_nfev=400)
            actual=kin.forward(fit.x)
            if (fit.success and np.linalg.norm(actual[:3,3]-observation[:3,3])<.001
                and np.degrees(Rotation.from_matrix(R.T@actual[:3,:3]).magnitude())<.5):
                candidates.append(fit.x)
        if not candidates:raise ValueError('No acceptable compact observation IK')
        q=min(candidates,key=lambda v:abs(upper_arm_angle(v)))
        targets=[]
        for name,z,seconds in [('observation',.42,3.),('pregrasp_air',.40,5.),
                               ('lower_air_stop_not_grasp',.39,4.),('lift_air',.42,6.)]:
            T=observation.copy();T[2,3]=z;targets.append((name,T,seconds))
    segments=[];max_position=0.;max_rotation=0.;max_joint_step=0.;arm_angles=[];fore_angles=[]
    for name,target,duration in targets:
        start=kin.forward(q);pos_distance=np.linalg.norm(target[:3,3]-start[:3,3])
        angle=Rotation.from_matrix(start[:3,:3].T@target[:3,:3]).magnitude()
        count=max(20,int(np.ceil(pos_distance/.002)),int(np.ceil(angle/np.deg2rad(1))))
        slerp=Slerp([0,1],Rotation.from_matrix(np.array([start[:3,:3],target[:3,:3]])))
        points=[{'positions_rad':q.tolist(),'time_from_start_sec':0.,'tcp_matrix':start.tolist()}]
        for i in range(1,count+1):
            u=i/count
            blend=u*u*(3-2*u)
            xyz=start[:3,3]+blend*(target[:3,3]-start[:3,3])
            desired_R=slerp(blend).as_matrix();seed=q.copy()
            def residual(v):
                actual=kin.forward(v)
                return np.r_[50*(actual[:3,3]-xyz),
                    2*Rotation.from_matrix(desired_R.T@actual[:3,:3]).as_rotvec(),.01*(v-seed)]
            fit=least_squares(residual,seed,bounds=(low,high),max_nfev=120,
                              xtol=1e-8,ftol=1e-8,gtol=1e-8)
            actual=kin.forward(fit.x)
            dp=float(np.linalg.norm(actual[:3,3]-xyz))
            dr=float(np.degrees(Rotation.from_matrix(desired_R.T@actual[:3,:3]).magnitude()))
            dq=float(np.max(np.abs(fit.x-seed)))
            if not fit.success or dp>.001 or dr>.5 or dq>.08:
                raise ValueError(f'{name} step {i}: IK/continuity failed: {dp*1000:.3f}mm {dr:.3f}deg {dq:.3f}rad')
            q=fit.x;max_position=max(max_position,dp);max_rotation=max(max_rotation,dr);max_joint_step=max(max_joint_step,dq)
            arm_angles.append(float(np.degrees(upper_arm_angle(q))))
            _,fore=arm_vectors(q)
            fore_angles.append(float(np.degrees(np.arctan2(fore[2],np.linalg.norm(fore[:2])))))
            points.append({'positions_rad':q.tolist(),'time_from_start_sec':duration*u,'tcp_matrix':actual.tolist()})
        segments.append({'name':name,'duration_sec':duration,'target_tcp_matrix':target.tolist(),'points':points})
        print(f'{name}: {count} steps; TCP {[round(x,3) for x in target[:3,3]]}',flush=True)
    result={'artifact_type':'kinematic_air_preview_NOT_EXECUTABLE','arm':'right',
        'created_at':datetime.now(timezone.utc).isoformat(),'model_path':str(model),
        'model_sha256':hashlib.sha256(model.read_bytes()).hexdigest(),
        'source_state':states[-1],'start_joints':initial.tolist(),'joint_names':kin.joint_names,
        'historical_table_reference':historical,'segments':segments,
        'metrics':{'max_position_error_mm':max_position*1000,'max_rotation_error_deg':max_rotation,
                   'max_neighbor_joint_step_rad':max_joint_step,
                   'upper_arm_tilt_range_deg':[min(arm_angles),max(arm_angles)],
                   'upper_arm_deviation_from_down_range_deg':[90+min(arm_angles),90+max(arm_angles)],
                   'forearm_tilt_from_horizontal_range_deg':[min(fore_angles),max(fore_angles)]},
        'approach_from_actual_state_planned':not (args.compact_work_segment or args.typing_posture),
        'typing_posture_work_segment_only':args.typing_posture,
        'compact_work_segment_only':args.compact_work_segment,
        'gripper_command':None,'grasp_center_offset_measured':False,
        'self_environment_collision_checked':False,'real_motion_verified':False,
        'execution_authorized':False,
        'notes':['No table or cube present per user.','Targets describe TCP air motion, not cube-center grasp targets.',
                 'Historical table is reference only; no tool-envelope or full-arm collision guarantee.',
                 'No hardware execution schema; use separate reviewed collision-aware plans before motion.',
                 'Observation onward holds one downward orientation.',
                 'Compact mode omits the approach from the actual robot state; do not treat the animation reset as a valid motion.']}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    serialized=json.dumps(result,indent=2)
    with args.output.open('x') as h:h.write(serialized)
    print(json.dumps(result['metrics']));print(args.output)


if __name__=='__main__':main()
