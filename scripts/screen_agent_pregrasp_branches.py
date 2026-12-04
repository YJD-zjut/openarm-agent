"""Agent-requested nearest IK branch search using existing 6D bounded solver."""
import argparse,json,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from planning.compensation_aware_reference import bounded_reference
from controllers.serial_chain_kinematics import SerialChainKinematics
from run_right_pose6d_steps import capture


def main():
 ap=argparse.ArgumentParser();ap.add_argument('session',type=Path);ap.add_argument('--geometry-source',type=Path);ap.add_argument('--goal-key',choices=['pregrasp','grasp'],default='pregrasp');a=ap.parse_args();out=a.session/'branch_screen';out.mkdir(exist_ok=False)
 expected=json.loads((ROOT/'generated/j4_terminal_test/last_cartesian_state.json').read_text())['wire_q'];actual,wire=capture(out/'anchor',expected)
 geo=json.loads((a.geometry_source or a.session/'geometry_preview.json').read_text());model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');rows=[]
 for i,c in enumerate(geo['candidates']):
  if c['strategy']!='top_down':continue
  row={'candidate_index':i,'strategy':c['strategy'],'goal':c['key_tcp_poses'][a.goal_key]}
  try:
   _,e=bounded_reference(model,actual,wire,np.array(row['goal']),motion_seconds=8.)
   q=np.array(e['endpoint_nominal_rad']);row.update(passed=True,q=q.tolist(),distance_from_actual_rad=float(np.linalg.norm(q-actual)),minimum_joint_margin_rad=float(np.minimum(q-model.lower_bounds,model.upper_bounds-q).min()),bounded_reference_evidence=e)
  except ValueError as exc:row.update(passed=False,error=str(exc))
  rows.append(row)
 report={'hardware_commands':0,'new_thresholds':False,'method':'existing bounded_reference default reserve and solver, ranking by joint distance','source_revision':geo['revision'],'goal_key':a.goal_key,'geometry_source':str(a.geometry_source or a.session/'geometry_preview.json'),'actual':actual.tolist(),'retained':list(wire),'candidates':rows}
 good=[r for r in rows if r['passed']]
 if good:report['selected']=min(good,key=lambda r:r['distance_from_actual_rad'])
 (out/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
if __name__=='__main__':main()
