"""Existing frozen 6D final-approach preparation. No motion execution option."""
import argparse,json,sys
from pathlib import Path
from types import SimpleNamespace
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from execute_moveit_then_pose6d import HardwareHooks
from controllers.serial_chain_kinematics import SerialChainKinematics


def main():
 ap=argparse.ArgumentParser();ap.add_argument('session',type=Path);a=ap.parse_args();out=a.session/'final_approach_preparation';out.mkdir(exist_ok=False)
 branch=json.loads((a.session/'branch_screen/report.json').read_text());decision=json.loads((a.session/'decision.json').read_text())['answer'];assert decision['next_skill']=='prepare_grasp';goal=np.array(branch['selected']['goal'])
 args=SimpleNamespace(output=out,bridge='http://127.0.0.1:18765',motion_seconds=8,position_tolerance_mm=3.,orientation_tolerance_deg=1.,config=ROOT/'config/moveit_pose6d_frozen.yaml',binary=ROOT/'generated/pose6d_runtime/build/cartesian_outer_loop',check_live_corridor=True)
 h=HardwareHooks(args,goal);h.model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');h.retained=json.loads((ROOT/'generated/j4_terminal_test/last_cartesian_state.json').read_text())['wire_q'];report={'motion_commands':0,'new_thresholds':False,'new_contact_exemptions':False,'goal':goal.tolist(),'geometry_source':branch['geometry_source'],'source_revision':branch['source_revision'],'temporal_geometry_requires_agent_assessment':True}
 try:
  h.snapshot('before_final_approach_preparation');h.prepare(goal);report.update(prepared=True,duration_s=h.duration,collision_corridor=json.loads((out/'runtime_correction_corridor.json').read_text()))
 except Exception as exc:
  report.update(prepared=False,error=str(exc));cp=out/'runtime_correction_corridor.json'
  if cp.exists():report['collision_corridor']=json.loads(cp.read_text())
 (out/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
if __name__=='__main__':main()
