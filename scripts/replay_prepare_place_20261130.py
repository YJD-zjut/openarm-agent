"""Saved RGB-D replay only. ROI is an offline test fixture, not a live Agent decision."""
import json, sys, hashlib
from pathlib import Path
import numpy as np, yaml
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from planning.prepare_grasp import backproject_target
from planning.prepare_place import prepare_place
from controllers.serial_chain_kinematics import SerialChainKinematics
from scene.manager import pose


def main():
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--wide-region-fixture',action='store_true');args=parser.parse_args()
    out=ROOT/'results/pick_place_development_20261130';out.mkdir(exist_ok=True)
    if args.wide_region_fixture:
        out=out/'wide_region_fixture';out.mkdir(exist_ok=True)
    source=ROOT/'logs/agent_lift_20261130_01/scene_readback.json'
    scene=json.loads(source.read_text())
    protected={o['id']:{'location':'world','value':o} for o in scene['world']['collision_objects'] if o['id']=='front_table'}
    protected.update({a['object']['id']:{'location':'attached','value':a} for a in scene['robot_state']['attached_collision_objects'] if a['object']['id']=='right_d435_bracket_envelope'})
    manifest={'source':str(source.relative_to(ROOT)),'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
              'protected':protected,'robot_model':'generated/v10_bimanual_stock_gravity.urdf',
              'robot_model_sha256':hashlib.sha256((ROOT/'generated/v10_bimanual_stock_gravity.urdf').read_bytes()).hexdigest()}
    (ROOT/'config/scene/measured_20261130.json').write_text(json.dumps(manifest,indent=2))
    session=ROOT/'results/agent_restart_20261130_1796009473715929446'
    meta=json.loads((session/'after_lift_30mm/d415.json').read_text());depth=np.load(session/'after_lift_30mm/d415_depth.npy')
    board=json.loads((ROOT/'results/deepseek_prepare_grasp_review/dual_board_current_1795873544/result.json').read_text())['rows'][0]
    hand=np.array(yaml.safe_load((ROOT/'results/EASG-E03/new_handeye_20261127/candidate_hand.yaml').read_text())['calibration']['T_ee_camera']['matrix'])
    shift=np.eye(4);shift[2,3]=-.067
    base_camera=np.array(board['T_base_tcp'])@shift@hand@np.linalg.inv(np.array(board['T_d415_d435_measured']))
    polygon=[[100,130],[239,130],[239,349],[100,349]]
    if args.wide_region_fixture:polygon=[[100,130],[539,130],[539,349],[100,349]]
    optical=backproject_target(depth,meta['rgbd'],polygon);points=optical@base_camera[:3,:3].T+base_camera[:3,3]
    # Historical replay selection uses the pre-existing analytic table inlier band,
    # NOT a new runtime contact condition or success threshold.
    normal=np.array([-.03967984,.000856624,.999212078]);d=-.316035496
    table=points[np.abs(points@normal+d)<.002]
    np.save(out/'table_points_base.npy',table)
    kin=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
    before=json.loads((session/'after_completed_closure/d435.json').read_text())
    surface=json.loads((session/'final_target_recovery/automatic_geometry.json').read_text())['surface']
    z=np.array(surface['normal_base']);x=np.array(surface['major_axis_base']);y=np.cross(z,x);y/=np.linalg.norm(y);x=np.cross(y,z)
    obj=np.eye(4);obj[:3,:3]=np.c_[x,y,z];obj[:3,3]=np.array(surface['top_center_base_m'])-.025*z
    local=np.linalg.inv(kin.forward(before['joint_state']['position']))@obj
    result=prepare_place(table,object_dimensions=[.05]*3,tcp_object=local,heading_base=x,
        support_normal_hint=[0,0,1],clearance_m=0.,preplace_offset_m=.08,revision=meta['revision'])
    result.update(hardware_commands=0,source='historical_RGBD_NOT_current_observation',
        fixture_roi_px=polygon,table_inlier_points=len(table),tcp_object=local.tolist(),
        note='zero-clearance endpoint is geometry-only; support contact policy NOT authorized')
    cube=next(o for o in scene['world']['collision_objects'] if o['id']=='current_target_red_cube')
    cube['operation']=0
    cube['header']={'frame_id':'openarm_right_hand_tcp'};cube['pose']=pose(local)
    result['request_local_attachment']={'link_name':'openarm_right_hand_tcp','object':cube,
        'touch_links':['openarm_right_hand','openarm_right_hand_tcp','openarm_right_right_finger','openarm_right_left_finger']}
    (out/'place_replay.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({k:result[k] for k in ['status','reason','table_inlier_points','support_rms_m','base_tcp','preplace_base_tcp']}))
if __name__=='__main__':main()
