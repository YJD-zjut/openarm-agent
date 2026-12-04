"""Open-gripper recovery over existing planner/executor; no hardware execution here."""
from copy import deepcopy
import hashlib,json,os,shutil,time,zlib
from pathlib import Path
import numpy as np
from scene.manager import pose,transform

ROOT=Path(__file__).resolve().parents[3]
A=ROOT/'integrations/codex_openarm_mcp';BASE=A/'runtime/skills'
SKILL='retreat_for_observation'


def derive_goal(actual_tcp,candidate,normal,mode):
    """Use previous clearance length, never previous target XYZ as new target."""
    actual=transform(actual_tcp);pre=transform(candidate['key_tcp_poses']['pregrasp'])
    grasp=transform(candidate['key_tcp_poses']['grasp'])
    n=np.asarray(normal,float);n=n/np.linalg.norm(n)
    delta=pre[:3,3]-grasp[:3,3]
    if mode=='support_normal':delta=n*float(np.linalg.norm(delta))
    elif mode!='reverse_approach':raise ValueError('unknown_retreat_mode')
    if not np.isfinite(delta).all() or np.linalg.norm(delta)==0:raise ValueError('prior_clearance_has_no_support_departure')
    goal=actual.copy();goal[:3,3]+=delta
    return goal,{'source':'current_encoder_FK_plus_prior_pregrasp_clearance_not_old_target_pose',
        'mode':mode,'delta_m':delta.tolist(),'normal':n.tolist(),'orientation_unchanged':True}


def require_stage(stage,parent):
    if (stage.get('phase') not in ('approached','aligned') or not stage.get('stage_token')
        or stage.get('receipt',{}).get('bundle_id')!=parent
        or stage.get('snapshot_incompatible')):raise ValueError('confirmed_preclosure_stage_required')


def current_open(actual,parent):
    """Check same measured opening within original gripper feedback bound."""
    msg=actual['full_joint_state'];j=msg['name'].index('openarm_right_finger_joint1')
    reference=parent['robot']['full_joint_state'];k=reference['name'].index('openarm_right_finger_joint1')
    current=actual['motor_feedback']['8'];wire=parent['robot']['wire_feedback']['8']
    # Existing startup/holding gripper feedback bound, unchanged (.03 motor rad).
    if abs(current['q']-wire['q'])>.03:
        raise ValueError('measured_gripper_changed_since_open_receipt')
    return {'measured_slide_m':msg['position'][j],'prior_slide_m':reference['position'][k],
            'source':'current_measured_gripper_and_preclosure_executor_receipt','opening_commands':0}


def candidate_from_parent(parent):
    manifest=json.loads((parent/'bundle.json').read_text())
    name='continuation' if manifest.get('continuation') else 'opening_preparation'
    p=parent/(name+'.json')
    if hashlib.sha256(p.read_bytes()).hexdigest()!=manifest['sha256'][name]:raise ValueError('parent_geometry_changed')
    return json.loads(p.read_text())['candidate']


def cube_surface_bounds(bounds,edge_m=.05):
    """Necessary size consistency, not an outlier filter or a pose certificate."""
    b=np.asarray(bounds,float);diagonal=np.sqrt(3)*edge_m
    if b.shape!=(2,3) or not np.isfinite(b).all() or np.any(b[1]<b[0]):
        raise ValueError('invalid_target_depth_bounds')
    if np.any(b[1]-b[0]>diagonal):
        raise ValueError('target_depth_extent_inconsistent_with_cube_size')
    return b


def occupancy(snapshot_reference):
    """Conservative visible red-depth envelope, NOT a full-box pose estimate."""
    from openarm_mcp.task_evidence import load
    from openarm_mcp.grasp_preview import GraspPreview
    from openarm_mcp.snapshot_store import SnapshotStore
    from openarm_mcp.decision_evidence import DecisionEvidence
    snap,folder=load(snapshot_reference);review=DecisionEvidence(GraspPreview(SnapshotStore()));bounds=[];sources=[];rejected=[]
    for camera,frame in snap['frames'].items():
        frame=deepcopy(frame)
        rgb=folder/(camera+'.rgb.jpg');depth=folder/(camera+'.depth.f32.zlib')
        if not rgb.exists() or not depth.exists():continue
        frame.update(image_bytes=rgb.read_bytes(),depth_bytes=zlib.decompress(depth.read_bytes()))
        row,_=review.camera_analysis(frame);b=row.get('visible_red_surface',{}).get('base_xyz_bounds_m')
        if b:
            try:b=cube_surface_bounds(b)
            except ValueError as error:
                rejected.append({'camera':camera,'reason':str(error),'bounds_m':b});continue
            bounds.append(b);sources.append({'camera':camera,'revision':frame['revision'],
                'calibration':frame.get('calibration_reference'),'bounds_m':b.tolist()})
    if not bounds:raise ValueError('fresh_target_depth_occupancy_invalid: '+json.dumps(rejected,sort_keys=True))
    # Never union incompatible camera hypotheses into one giant object. A real
    # cube cannot span more than its diagonal on any base-coordinate axis.
    combined=np.array([np.min([b[0] for b in bounds],axis=0),np.max([b[1] for b in bounds],axis=0)])
    cube_surface_bounds(combined)
    # A known 50mm cube may extend one diagonal from any observed surface point.
    # This is an intentionally conservative occupancy hypothesis, never a pose fit.
    extent=np.sqrt(3)*.05
    lo=np.min([b[0] for b in bounds],axis=0)-extent
    hi=np.max([b[1] for b in bounds],axis=0)+extent
    t=np.eye(4);t[:3,3]=(lo+hi)/2
    obj={'id':'current_target_red_cube','header':{'frame_id':'world'},'pose':pose(t),
        'primitives':[{'type':1,'dimensions':(hi-lo).tolist()}],'primitive_poses':[pose(np.eye(4))],'operation':0}
    return obj,{'source':'fresh_baseline_red_depth_bounds_plus_known_cube_diagonal',
        'snapshot_id':snap['snapshot_id'],'cameras':sources,'full_object_pose_estimated':False,
        'outliers_removed':False,'calibration_independently_verified':False,'object_size_m':.05,'rejected_camera_evidence':rejected,
        'size_consistency':'all admitted surface bounds and their cross-camera union fit cube diagonal; not full pose validation'}


def prepare(payload):
    import rclpy
    from uuid import uuid4
    from scipy.spatial.transform import Rotation
    from controllers.serial_chain_kinematics import SerialChainKinematics
    from task_runtime.runtime_reader import PassiveRuntimeReader
    from task_runtime.moveit_port import MoveItPlanningPort
    from scene.ros_backend import MoveItSceneBackend
    from scene.manager import SceneManager
    from openarm_mcp.stage_evidence import StageEvidence
    from openarm_mcp.task_evidence import bind
    from opening_preparation import retained_handoff_required
    from continuation import preparation_rejection
    stage=StageEvidence().current(payload['snapshot']);parent=BASE/payload['parent_bundle_id'];require_stage(stage,parent.name)
    pm=json.loads((parent/'bundle.json').read_text());prior=json.loads((parent/'execution/result.json').read_text())
    candidate=candidate_from_parent(parent)
    out=A/'runtime/preparation'/('retreat_'+uuid4().hex);out.mkdir(parents=True)
    (out/'input.json').write_text(json.dumps(payload,indent=2));reader=None
    model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
    rclpy.init();node=rclpy.create_node('codex_observation_retreat_preparation')
    try:
        reader=PassiveRuntimeReader(node,model,ROOT/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json',root=ROOT,bus='can0',read_timeout_s=4.)
        actual=reader()
        if actual['driver_pid']!=pm['driver_pid']:raise ValueError('current_driver_changed')
        opened=current_open(actual,prior)
        protected=json.loads((ROOT/'config/scene/measured_20261130.json').read_text())['protected']
        table=protected['front_table']['value']['pose']['orientation']
        normal=Rotation.from_quat([table[k] for k in 'xyzw']).as_matrix()[:,2]
        goal,derivation=derive_goal(model.forward(actual['actual_q']),candidate,normal,payload.get('retreat_mode','support_normal'))
        backend=MoveItSceneBackend(node,timeout_sec=4.);scene=backend.read()
        if any(a['object']['id'] not in protected for a in scene['robot_state']['attached_collision_objects']):raise ValueError('open_retreat_requires_no_carried_object')
        if payload.get('retreat_target_surface'):
            surface=payload['retreat_target_surface'];n=np.asarray(surface['normal_base']);x=np.asarray(surface['major_axis_base'])
            t=np.eye(4);t[:3,:3]=np.c_[x,np.cross(n,x),n];t[:3,3]=np.asarray(surface['top_center_base_m'])-.025*n
            target={'id':'current_target_red_cube','header':{'frame_id':'world'},'pose':pose(t),'primitives':[{'type':1,'dimensions':[.05]*3}],'primitive_poses':[pose(np.eye(4))],'operation':0}
            evidence={'source':'new_same_snapshot_original_RGBD_estimator','snapshot_id':payload['snapshot']['snapshot_id'],'provenance':payload.get('retreat_target_provenance'),'calibration_independently_verified':False}
        else:
            target,evidence=occupancy(payload['snapshot_reference'])
        manager=SceneManager(backend,out/'scene_state.json',protected)
        (out/'scene_before.json').write_text(json.dumps(scene,indent=2))
        manager.update_world(target,revision=payload['snapshot']['snapshot_id'])
        (out/'occupancy.json').write_text(json.dumps(evidence,indent=2))
        settings=dict(motion_seconds=8,opening_target_m=.044,opening_samples=33,joint_goal_tolerance_rad=.00001,
            allowed_planning_time_s=10.,planning_attempts=10,velocity_scaling=.15,acceleration_scaling=.1,
            collision_sample_spacing_rad=.01,service_timeout_s=4.,planning_timeout_s=25.,opening_duration_s=3.,opening_steps=20)
        port=MoveItPlanningPort(node,model,out/'plans',settings)
        planned=port._prepare_pose({'robot':actual},goal.tolist(),payload['snapshot']['frames']['d435']['revision'])
        if planned.get('status')!='succeeded':return {**planned,'status':'rejected','hardware_commands':0,'artifacts':str(out)}
        directory=BASE/('observation_retreat_'+uuid4().hex);directory.mkdir()
        for key in ('plan','goal','review'):shutil.copyfile(planned['bundle'][key],directory/(key+'.json'))
        review=json.loads((directory/'review.json').read_text());review.update(request_id=directory.name,trajectory_and_correction_authorized=True)
        (directory/'review.json').write_text(json.dumps(review,indent=2))
        env_keys={'AMENT_PREFIX_PATH','COLCON_PREFIX_PATH','CMAKE_PREFIX_PATH','LD_LIBRARY_PATH','PYTHONPATH','ROS_DISTRO','ROS_VERSION','ROS_PYTHON_VERSION','ROS_DOMAIN_ID','ROS_LOCALHOST_ONLY','RMW_IMPLEMENTATION'}
        (directory/'ros_environment.json').write_text(json.dumps({k:v for k,v in os.environ.items() if k in env_keys},indent=2))
        spec={'parent_bundle_id':parent.name,'stage_token':stage['stage_token'],'derivation':derivation,'open_feedback':opened,'target_occupancy':evidence}
        (directory/'retreat.json').write_text(json.dumps(spec,indent=2))
        facts={'recovery_requested':True,'actual_state_fresh':True,'closure_state':'open','retreat_path_reviewed':True}
        manifest={'skill':SKILL,'source':'current_robot_planning','replay':False,'phase':stage['phase'],'evidence':facts,
            'driver_pid':actual['driver_pid'],'revision':payload['snapshot']['frames']['d435']['revision'],'goal_key':'target',
            'requires_retained_jtc_handoff':retained_handoff_required(actual),'task':'open-gripper observation recovery; no closure or carrying',
            'sha256':{k:hashlib.sha256((directory/(k+'.json')).read_bytes()).hexdigest() for k in ('plan','goal','review','ros_environment','retreat')}}
        (directory/'bundle.json').write_text(json.dumps(manifest,indent=2));bind(directory,payload['snapshot_reference'])
        return {'status':'prepared','result':{'bundle_id':directory.name,'skill':SKILL,'phase':stage['phase'],'source_phase':stage['phase'],'stage_token':stage['stage_token'],'evidence':facts,'executed':False},'hardware_commands':0,'artifacts':str(out),
            'next_step':'Execute only this newly checked retreat bundle. After its confirmed arrival, use returned fresh dual images and generate a NEW grasp preview; old target geometry remains invalid.'}
    except Exception as error:return preparation_rejection(out,error)
    finally:
        if reader:reader.close()
        node.destroy_node();rclpy.shutdown()


def validate_execution(directory,manifest):
    from openarm_mcp.stage_evidence import StageEvidence
    p=directory/'retreat.json'
    if hashlib.sha256(p.read_bytes()).hexdigest()!=manifest['sha256']['retreat']:raise ValueError('retreat_geometry_changed')
    spec=json.loads(p.read_text());stage=StageEvidence().current();require_stage(stage,spec['parent_bundle_id'])
    if stage['stage_token']!=spec['stage_token']:raise ValueError('retreat_stage_or_reference_changed')
