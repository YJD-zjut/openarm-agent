#!/usr/bin/env python3
"""Resume only the refused 6D correction; never replay its completed trajectory.
Default prepares and collision-checks; --execute requires a fresh prepared binding.
"""
import argparse,json,sys,time,hashlib
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import yaml
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from execute_moveit_then_pose6d import HardwareHooks,read,save
from controllers.serial_chain_kinematics import SerialChainKinematics
from execution.moveit_pose6d import pose_matrix,assert_no_incident

def main():
 p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--goal',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--execute',action='store_true');p.add_argument('--rebind-hold',type=Path);a=p.parse_args()
 source=a.source.resolve();out=a.output.resolve();assert_no_incident(source);assert_no_incident(out)
 prior=read(source/'result.json');move=read(source/'moveit/execution.json');handoff=read(source/'handoff/handoff_result.json')
 if prior.get('error')!='seeded_reference_exceeds_joint_bounds' or move.get('success') is not True or handoff.get('switch_ok') is not True:
  raise RuntimeError('resume_requires_completed_trajectory_and_refused_correction')
 goal=pose_matrix(read(a.goal)['key_tcp_poses']['pregrasp'])
 args=SimpleNamespace(output=out,bridge='http://127.0.0.1:18765',motion_seconds=8,
  position_tolerance_mm=3.,orientation_tolerance_deg=1.,
  config=ROOT/'config/moveit_pose6d_frozen.yaml',binary=ROOT/'generated/pose6d_runtime/build/cartesian_outer_loop',check_live_corridor=True)
 h=HardwareHooks(args,goal);h.model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');h.retained=handoff['retained_reference_rad'];state=h.snapshot('current')
 if not a.execute:
  anchor=handoff['after']['q']
  if a.rebind_hold is not None:
   hold=read(a.rebind_hold/'outcome.json')
   if hold.get('static_watch_passed') is not True or time.time()-(a.rebind_hold/'outcome.json').stat().st_mtime>60:
    raise RuntimeError('fresh_verified_static_hold_required')
   from j4_terminal_test import latest
   wire,anchor=latest(a.rebind_hold/'raw_can.jsonl')
   from execution.retained_handoff import require_continuity
   require_continuity(wire,h.retained)
  if np.max(abs(np.array(state['joint_state']['position'])-anchor))>=.003:raise RuntimeError('held_posture_changed_since_refusal')
  h.prepare(goal)
  save(out/'resume_binding.json',{'source':str(source),'goal_sha256':hashlib.sha256(a.goal.read_bytes()).hexdigest(),'prepared_unix_ns':time.time_ns(),'trajectory_replay':False,'correction_only':True})
  print('CORRECTION_PREPARED; no motion sent');return
 binding=read(out/'resume_binding.json')
 if time.time_ns()-binding['prepared_unix_ns']>120_000_000_000:raise RuntimeError('prepared_correction_expired')
 if binding['source']!=str(source) or binding['goal_sha256']!=hashlib.sha256(a.goal.read_bytes()).hexdigest():raise RuntimeError('resume_binding_changed')
 if read(out/'runtime_correction_corridor.json').get('passed') is not True:raise RuntimeError('correction_corridor_not_passed')
 config=yaml.safe_load((out/'bound.yaml').read_text())['cartesian_position_outer_loop']['ros__parameters']
 if np.max(abs(np.array(state['joint_state']['position'])-config['expected_initial_actual']))>=.003:raise RuntimeError('prepared_actual_anchor_changed')
 # Revalidate current scene; no old collision certificate across the handoff.
 ref=np.loadtxt(out/'reference.csv',delimiter=',',skiprows=1);seed=np.array(config['initial_correction_rad']);h.check_live_correction_corridor(ref[:,1:],ref[:,1:]+seed)
 with (out/'resume_execution_claim.json').open('x') as f:json.dump({'correction_only':True,'trajectory_replay':False,'unix_ns':time.time_ns()},f)
 h.duration=float(ref[-1,0]);result={'success':False,'trajectory_replay':False,'gripper_commands':0}
 try:
  corrected=h.correct();result['correction']=corrected
  if not corrected.get('completed') or corrected.get('guard_fault') is not None:raise RuntimeError('correction_incomplete_or_guard_fault')
  observed=h.observe();result['observation']=observed
  result['assessment']=h.assess(goal,observed);result['success']=result['assessment'].get('arrived') is True
 finally:save(out/'resume_result.json',result)
 print(json.dumps({k:v for k,v in result.items() if k!='observation'},indent=2));sys.exit(0 if result['success'] else 1)
if __name__=='__main__':main()
