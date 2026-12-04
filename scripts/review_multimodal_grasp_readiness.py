"""Read-only Agent readiness: raw dual RGB + RGB-D + measured joints + nominal tool.
No motion/action clients. Hidden fingers are predictions, never observed truth.
"""
import argparse,json,struct,sys
from pathlib import Path
import cv2,numpy as np,yaml
from scipy.spatial.transform import Rotation
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts'),str(ROOT/'external/openarm_agent')]
from preview_current_dual_rgbd_grasp import capture
from controllers.serial_chain_kinematics import SerialChainKinematics
from planning.object_grasp import preview_object_grasp
from openarm_agent.vlm import GPTBackend

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--selection',type=Path,required=True);ap.add_argument('--feedback',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--evidence-only',action='store_true');a=ap.parse_args();out=a.output;out.mkdir(parents=True,exist_ok=False)
    frames={};images=[]
    for cam,path in [('d415','/observation/global_rgbd'),('d435','/observation/local_rgbd')]:
        frames[cam],jpeg=capture(out,cam,path);images.append(jpeg)
    # Read actual gripper state separately; /local_rgbd exposes seven arm joints.
    import rclpy
    from rclpy.node import Node
    from sensor_msgs.msg import JointState
    import time
    rclpy.init();node=Node('read_readiness_gripper_state');states=[];node.create_subscription(JointState,'/joint_states',states.append,10);deadline=time.monotonic()+3
    while not states and time.monotonic()<deadline:rclpy.spin_once(node,timeout_sec=.05)
    if not states:raise RuntimeError('fresh_gripper_state_missing')
    state=states[-1];finger=float(state.position[list(state.name).index('openarm_right_finger_joint1')]);node.destroy_node();rclpy.shutdown()
    if not 0<=time.time_ns()-(state.header.stamp.sec*10**9+state.header.stamp.nanosec)<500000000:raise RuntimeError('stale_gripper_feedback')
    model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');q=np.array(frames['d435']['joint_state']['position']);tcp=model.forward(q)
    hand_camera=np.array(yaml.safe_load((ROOT/'results/EASG-E03/new_handeye_20261127/candidate_hand.yaml').read_text())['calibration']['T_ee_camera']['matrix']);shift=np.eye(4);shift[2,3]=-.067
    board=ROOT/'results/gpt_agent_api_review/gpt_6_2_sol/current_dual_board_1795934933';row=json.load(open(board/'result.json'))['rows'][0];bq=json.load(open(board/'pair_0/d435.json'))['joint_state']['position'];B=model.forward(bq)@shift@hand_camera@np.linalg.inv(np.array(row['comparison']['T_d415_d435_current_board']))
    cfg=yaml.safe_load((ROOT/'config/object_grasp_preview.yaml').read_text());selection=json.load(open(a.selection))['answer'];d=frames['d415'];image=cv2.imread(str(out/'d415.jpg'))
    geo=preview_object_grasp(image,np.load(out/'d415_depth.npy'),d['rgbd'],selection,cfg,revision=d['revision'],camera_to_base=B,current_tcp=tcp,geometry_verified=False)
    evidence={'camera_roles':{'d415':'fixed global object and complete tool context','d435':'wrist local visible finger and target context'},'revisions':{k:v['revision'] for k,v in frames.items()},'actual_joint_rad':q.tolist(),'actual_tcp_fk':tcp.tolist(),'finger_joint_m':finger,'finger_feedback_meaning':'single mirrored slide coordinate, not total jaw gap','historical_full_open_gap_mm':95,'full_open_gap_source':'operator physical measurement at full open, not current direct measurement','contact_offset_m':[0,0,.0134202646484],'contact_offset_source':'nominal URDF-derived, not independently measured','camera_transform_source':'historical real hand-eye + common-board relative-camera measurements; no new physical accuracy claim','last_execution':json.load(open(a.feedback)),'geometry_recovery':geo,'physical_geometric_uncertainty_quantified':False}
    if geo.get('status')=='preview':
        surface=geo['surface'];up=np.array(surface['normal_base']);center=np.array(surface['top_center_base_m'])-.025*up;center_tcp=(center-tcp[:3,3])@tcp[:3,:3];offset=np.array([0,0,.0134202646484]);foot=np.array(surface['footprint_base_m']);vertices=np.r_[foot,foot-.05*up];local=(vertices-tcp[:3,3])@tcp[:3,:3]
        evidence['current_target_geometry']={'cube_center_base_m':center.tolist(),'cube_center_tcp_m':center_tcp.tolist(),'nominal_contact_center_error_tcp_mm':((center_tcp-offset)*1000).tolist(),'object_tcp_bounds_m':[local.min(0).tolist(),local.max(0).tolist()],'top_dimensions_mm':[surface['length_m']*1000,surface['width_m']*1000],'depth_support':geo['depth_evidence']}
    # Use actual URDF collision origins, scaling and mirrored slide transforms.
    raw=(Path('/home/yjd/openarm_ws/src/openarm_description/meshes/ee/openarm_hand/collision/finger.stl')).read_bytes();count=struct.unpack_from('<I',raw,80)[0];mesh=np.unique(np.concatenate([np.frombuffer(raw,dtype='<f4',count=9,offset=84+i*50+12).reshape(3,3) for i in range(count)]),axis=0)
    hand_model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right',tip_link='openarm_right_hand');hand=hand_model.forward(q);fingers=[]
    for side in ['right','left']:
        link='openarm_right_'+side+'_finger';joint=next(j for j in model.robot.joints if j.child==link);collision=model.robot.link_map[link].collision
        def transform(origin):
            t=np.eye(4);t[:3,:3]=Rotation.from_euler('xyz',origin.rpy or [0,0,0]).as_matrix();t[:3,3]=origin.xyz or [0,0,0];return t
        T=hand@transform(joint.origin);T[:3,3]+=T[:3,:3]@np.array(joint.axis)*finger;T=T@transform(collision.origin)
        vertices=(mesh*np.array(collision.geometry.scale))@T[:3,:3].T+T[:3,3];v=(vertices-tcp[:3,3])@tcp[:3,:3];fingers.append({'side':side,'tcp_bounds_m':[v.min(0).tolist(),v.max(0).tolist()],'source':'nominal collision mesh transformed with measured joints and mirrored measured slide','observed_in_image':None})
    evidence['nominal_finger_envelopes']=fingers
    # Diagnostic regions in the current wrist view, not a segmentation or contact test.
    depth=np.load(out/'d435_depth.npy');rgb=cv2.imread(str(out/'d435.jpg'));yy,xx=np.indices(depth.shape)
    red=(rgb[:,:,2]>1.4*rgb[:,:,1])&(rgb[:,:,2]>1.4*rgb[:,:,0])&(rgb[:,:,2]>60)
    regions={'red_target_interior':red&(xx>460)&(xx<620)&(yy>170)&(yy<390),
             'visible_pad_interior':(xx>250)&(xx<290)&(yy>240)&(yy<330),
             'table_patch':(xx>340)&(xx<410)&(yy>360)&(yy<420)}
    stats={}
    for name,mask in regions.items():
        valid=mask&np.isfinite(depth)&(depth>0)
        stats[name]={'region_pixels':int(mask.sum()),'valid_points':int(valid.sum()),
                     'valid_fraction':float(valid.sum()/max(1,mask.sum())),
                     'depth_percentiles_m':np.percentile(depth[valid],[5,50,95]).tolist() if valid.any() else None}
    evidence['wrist_depth_diagnostic']={'regions':stats,'limitations':'Fixed image regions inspect depth availability only. No inferred contact, table plane or 3D clearance from these statistics. Near objects can lie inside the depth camera minimum range.'}
    (out/'evidence.json').write_text(json.dumps(evidence,indent=2,ensure_ascii=False))
    if a.evidence_only:
        print(json.dumps({'evidence':str(out/'evidence.json'),'hardware_commands':0}));return
    prompt=('You are the OpenArm manipulation Agent deciding readiness to ATTEMPT parallel-jaw grasp, not declaring grasp success. Image1 NEW D415 global; image2 NEW D435 wrist. Use both views together with the supplied current RGB-D and actual joint/FK evidence. The wrist camera mounting normally shows only one finger while open. Visibility of both fingers is NOT a prerequisite: a hidden finger may be predicted from tool geometry, explicitly labeled predicted. Equally, nominal geometry or a small FK residual alone does not prove correct physical contact. Weigh agreement, conflicts, uncertain geometry and available views; do not invent observed contacts or force a positive answer. No operator readiness verdict is included. Return JSON with next_skill (grasp/observe_local/observe_global/prepare_grasp), grasp_ready boolean, evidence_used array, predicted_vs_observed string, uncertainties array, reason string. Do not generate motion. After actual closure/lift success would require new depth/visual/gripper evidence. CURRENT EVIDENCE: '+json.dumps(evidence,ensure_ascii=False))
    b=GPTBackend();answer,_=b.complete(prompt,images=images,max_tokens=800);(out/'decision.json').write_text(json.dumps({'prompt':prompt,'answer':answer,'call':b.last_call,'hardware_commands':0},indent=2,ensure_ascii=False));print(json.dumps(answer,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
