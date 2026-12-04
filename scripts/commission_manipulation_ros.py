"""Real ROS integration probe. NO motor execution option; all actuators disarmed.

Reads current feedback/RGB-D/scene, checks actual service bindings, then may ask
Agent for prepare_grasp (planning-only). Does not restart or enable hardware.
"""
import argparse,json,sys,time,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'external/openarm_agent')]


def main():
 import rclpy,yaml
 import numpy as np
 from controllers.serial_chain_kinematics import SerialChainKinematics
 from task_runtime.runtime_reader import PassiveRuntimeReader
 from task_runtime.camera_geometry import ExistingCameraGeometry
 from task_runtime.wiring import assemble_openarm_session
 from openarm_agent.vlm import GPTBackend
 from scene.ros_backend import MoveItSceneBackend
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--agent-planning',action='store_true');ap.add_argument('--full-preparation',action='store_true');a=ap.parse_args()
 if a.output.exists():raise ValueError('choose_new_integration_directory')
 a.output.mkdir(parents=True);rclpy.init();node=rclpy.create_node('closed_loop_ros_integration_no_motion');reader=None;report={'mode':'real_ROS_planning_only','motion_commands':0,'gripper_commands':0,'CAN_sends':0,'hardware_enabled':False,'checks':{}}
 try:
  model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
  reader=PassiveRuntimeReader(node,model,ROOT/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json',root=ROOT,bus='can0',read_timeout_s=4.)
  current=reader();(a.output/'initial_runtime.json').write_text(json.dumps(current,indent=2));report['checks']['runtime_read']=True
  report['driver_pid']=current['driver_pid'];report['controllers']=current['controllers'];report['motor_states']={j:r['state'] for j,r in current['motor_feedback'].items()}
  camera=ExistingCameraGeometry(ROOT/'generated/v10_bimanual_stock_gravity.urdf',ROOT/'results/EASG-E03/new_handeye_20261127/candidate_hand.yaml',ROOT/'results/deepseek_prepare_grasp_review/dual_board_current_1795873544/result.json',board_row=0)
  settings=dict(motion_seconds=8,opening_target_m=.044,opening_samples=33,joint_goal_tolerance_rad=.00001,
      allowed_planning_time_s=10.,planning_attempts=10,velocity_scaling=.15,acceleration_scaling=.1,
      collision_sample_spacing_rad=.01,service_timeout_s=4.,planning_timeout_s=25.,opening_duration_s=3.,opening_steps=20)
  config=yaml.safe_load((ROOT/'config/object_grasp_preview.yaml').read_text())
  # Place settings are geometry-only fixtures here, NOT a commissioned contact policy.
  place=dict(heading_base=[1,0,0],support_normal_hint=[0,0,1],clearance_m=0.,preplace_offset_m=.08)
  backend=GPTBackend() if a.agent_planning else object()
  session=assemble_openarm_session(a.output/'session',
      {'object_id':'current_target_red_cube','semantic_target_id':'red_block','destination_id':'agent_selected_region'},
      root=ROOT,node=node,model=model,runtime_reader=reader,camera_geometry=camera,
      grasp_config=config,place_options=place,planning_settings=settings,scene_manifest=ROOT/'config/scene/measured_20261130.json',
      frozen_config=ROOT/'config/moveit_pose6d_frozen.yaml',frozen_binary=ROOT/'generated/pose6d_runtime/build/cartesian_outer_loop',
      acceptance={'position_tolerance_mm':3.,'orientation_tolerance_deg':1.},decision_backend=backend,hardware_enabled=False)
  observation=session.collect();report['checks']['rgbd_capture']=observation['available'];report['cameras']={name:('image' in row) for name,row in observation.get('frames',{}).items()}
  scene=observation.get('scene',{});(a.output/'initial_scene.json').write_text(json.dumps(scene,indent=2))
  report['world_ids']=[o['id'] for o in scene.get('world',{}).get('collision_objects',[])];report['attached_ids']=[o['object']['id'] for o in scene.get('robot_state',{}).get('attached_collision_objects',[])]
  session.providers['scenes']._check_protected(scene)
  report['checks']['protected_scene_geometry']=True
  report['checks']['provider_assembly']=True
  # Registered real GRASP must stop before callbacks when disarmed.
  probe=session.executor.execute({'request_id':'disarmed_probe','skill':'grasp','parameters':{}},session.journal.state())
  report['checks']['actuator_disarm']=probe.get('error')=='hardware_adapter_disarmed'
  report['disarm_probe']=probe
  # Numerical interface probe: sixteen encoder quanta in model space, NOT an
  # executable robot target. Actual wire references remain untouched in state.
  state=session.journal.state();port=session.providers['planning'];msg,actual,wire=port._q(state)
  target=actual.copy();quantum=16*25./65535.;j=next(i for i in range(7) if actual[i]+quantum<model.upper_bounds[i]);target[j]+=quantum
  before_scene=session.providers['scenes'].backend.read()
  probe_plan=port._plan(msg,actual,target)
  report['checks']['moveit_plan_only']=probe_plan['status']=='succeeded'
  probe_report={'artifact_type':'ROS_INTERFACE_PROBE_NOT_EXECUTABLE','motion_commands':0,
      'start_source':'fresh actual q, hypothetical synchronized start for numerical service probe ONLY',
      'real_wire_q':wire.tolist(),'real_actual_q':actual.tolist(),
      'reference_gap_rad':float(np.max(abs(wire-actual))),
      'target_source':'16 encoder quanta for nondegenerate plan-only service test','plan_response':probe_plan}
  if probe_plan['status']=='succeeded':
   check=port._check_path([p['positions'] for p in probe_plan['plan']['points']],msg)
   probe_report['collision_check']=check;report['checks']['state_validity_roundtrip']=check['status']=='succeeded'
  (a.output/'numerical_plan_probe.json').write_text(json.dumps(probe_report,indent=2))
  if a.agent_planning:
   decision=session.decider.decide(state,session.choices(state));session.journal.event('integration_agent_decision',decision)
   report['agent_decision']=decision;report['checks']['agent_roundtrip']=True
   (a.output/'agent_call.json').write_text(json.dumps(getattr(backend,'last_call',None),indent=2))
   if decision['skill']=='prepare_grasp':
    preview,obj=session.providers['geometry'].grasp(state,decision['parameters'])
    (a.output/'agent_geometry_preview.json').write_text(json.dumps({'preview':preview,'object':obj},indent=2))
    report['checks']['agent_to_geometry']=preview['status']=='preview';report['geometry_status']=preview['status']
    report['geometry_reason']=preview.get('reason');report['grasp_candidate_count']=len(preview.get('candidates',[]))
    if a.full_preparation and preview['status']=='preview':
     from copy import deepcopy
     # The motors are disabled and retained commands are from the voided trial.
     # This explicit shadow start is ONLY a ROS planning test, not execution admission.
     hypothetical=deepcopy(state);hypothetical['robot']['wire_q']=list(hypothetical['robot']['actual_q'])
     hypothetical['planning_context']='HYPOTHETICAL_SYNCED_AT_MEASURED_ACTUAL_NOT_EXECUTABLE'
     result=session.providers['planner'].prepare_grasp(hypothetical,decision['parameters'])
     (a.output/'complete_preparation_test.json').write_text(json.dumps({'artifact_type':'ROS_PREPARATION_TEST_NOT_EXECUTABLE','real_wire_references_unchanged':True,'result':result},indent=2))
     report['checks']['complete_grasp_preparation']=result['status']=='succeeded';report['complete_preparation_status']=result['status']
     report['complete_preparation_error']=result.get('error');report['dynamic_target_world_update']=True

  after_scene=session.providers['scenes'].backend.read()
  report['checks']['scene_world_unchanged']=before_scene['world']==after_scene['world']
  report['checks']['scene_attached_unchanged']=before_scene['robot_state']['attached_collision_objects']==after_scene['robot_state']['attached_collision_objects']
  report['completed_checks']=True
  session.journal.close()
 except Exception as exc:
  report['error']=str(exc);(a.output/'traceback.txt').write_text(traceback.format_exc())
 finally:
  if reader:reader.close()
  node.destroy_node();rclpy.shutdown();(a.output/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=='__main__':main()
