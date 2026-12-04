"""Offline lift candidate with carried object; no ROS or hardware commands."""
import argparse,json,sys
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--session',type=Path,required=True);ap.add_argument('--closure',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args();a.output.mkdir(exist_ok=False)
 e=json.load(open(a.session/'after_completed_closure/evidence.json'));d=json.load(open(a.closure/'outcome.json'));g=json.load(open(a.session/'final_target_recovery/automatic_geometry.json'))
 m=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');q=np.array(e['actual_joint_rad']);c=np.array(d['anchor']['refs']);offset=c-q;t=m.forward(q)
 # Reuse the selected candidate's planned lift displacement (105mm), with current orientation.
 selected=g['candidates'][0];height=selected['contact_centers_base_m']['lift'][2]-selected['contact_centers_base_m']['grasp'][2]
 low=np.maximum(m.lower_bounds,m.lower_bounds-offset);high=np.minimum(m.upper_bounds,m.upper_bounds-offset)
 foot=np.array(g['surface']['footprint_base_m']);normal=np.array(g['surface']['normal_base']);vertices=np.r_[foot,foot-.05*normal];local=(vertices-t[:3,3])@t[:3,:3];table=np.array(g['surface']['top_center_base_m'])-.05*normal
 times=np.linspace(0,12,25);nominal=[];commands=[];metrics=[];previous=q.copy()
 for sec in times:
  u=sec/12;s=10*u**3-15*u**4+6*u**5;goal=t.copy();goal[2,3]+=height*s
  def residual(x):
   actual=m.forward(x);return np.r_[actual[:3,3]-goal[:3,3],.15*Rotation.from_matrix(goal[:3,:3].T@actual[:3,:3]).as_rotvec()]
  if sec:
   fit=least_squares(residual,previous,bounds=(low,high),max_nfev=40,ftol=1e-11,xtol=1e-11,gtol=1e-11);previous=fit.x
  pose=m.forward(previous);world=local@pose[:3,:3].T+pose[:3,3]
  nominal.append(previous.copy());commands.append(previous+offset);metrics.append({'time_s':float(sec),'position_residual_mm':float(np.linalg.norm(pose[:3,3]-goal[:3,3])*1000),'orientation_residual_deg':float(np.linalg.norm(Rotation.from_matrix(goal[:3,:3].T@pose[:3,:3]).as_rotvec())*180/np.pi),'attached_cube_min_signed_height_above_inferred_table_mm':float(np.min((world-table)@normal)*1000)})
 nominal=np.array(nominal);commands=np.array(commands);velocity=np.gradient(commands,times,axis=0);acceleration=np.gradient(velocity,times,axis=0)
 report={'stage':'prepare_lift_offline_candidate','source_agent_decision':str(a.session/'after_completed_closure/agent_next_decision.json'),'hardware_commands':0,'execution_authorized':False,'duration_s':12,'lift_height_m':height,'actual_start_rad':q.tolist(),'retained_reference_rad':c.tolist(),'initial_command_offset_rad':offset.tolist(),'first_command_continuity_error_rad':float(np.max(abs(commands[0]-c))),'finger_position_m':e['finger_joint_m'],'attached_cube_model':'50mm box carried rigidly in actual TCP frame, contingent on retention and prior object stationarity','max_joint_velocity_rad_s':np.max(abs(velocity),axis=0).tolist(),'max_joint_acceleration_rad_s2':np.max(abs(acceleration),axis=0).tolist(),'minimum_command_joint_margin_rad':float(np.min(np.minimum(commands-m.lower_bounds,m.upper_bounds-commands))),'waypoint_metrics':metrics,'points':[{'time_s':float(sec),'nominal_q_rad':n.tolist(),'seeded_command_q_rad':c.tolist()} for sec,n,c in zip(times,nominal,commands)],'remaining_review':['Full robot, attached block, camera/bracket and environment path check not completed.','Physical retention is untested; model does not establish grip force.','Inferred table uses earlier object plane and nominal height, not an independent current table fit.','No new acceptance thresholds or stop rules introduced. Existing execution checks still need review before dispatch.']}
 (a.output/'candidate.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k not in ['points','waypoint_metrics']},indent=2))
if __name__=='__main__':main()
