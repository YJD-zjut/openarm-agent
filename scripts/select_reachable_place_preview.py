"""Finite offline region/yaw search. Never selects a motor displacement by hand."""
import json,sys
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics
from planning.prepare_place import prepare_place


def main():
 import argparse
 parser=argparse.ArgumentParser();parser.add_argument('--directory',type=Path,default=ROOT/'results/pick_place_development_20261130');a=parser.parse_args()
 p=a.directory;old=json.loads((p/'place_replay.json').read_text());points=np.load(p/'table_points_base.npy')
 model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
 session=ROOT/'results/agent_restart_20261130_1796009473715929446'
 seed=np.array(json.loads((session/'after_completed_closure/d435.json').read_text())['joint_state']['position'])
 hull=np.array(old['observed_region_hull_uv_m']);lo=hull.min(0);hi=hull.max(0)
 basis=np.array(old['base_object'])[:3,:3];audit=[];success=[]
 for yaw in [0,90,180,270]:
  heading=basis[:,:2]@np.array([np.cos(np.deg2rad(yaw)),np.sin(np.deg2rad(yaw))])
  for u in np.linspace(lo[0],hi[0],5):
   for v in np.linspace(lo[1],hi[1],5):
    # uv is expressed in the rotated footprint basis of this candidate.
    shift=basis[:,:2]@np.array([u,v]);y=np.cross(basis[:,2],heading)
    offset=[shift@heading,shift@y]
    candidate=prepare_place(points,object_dimensions=[.05]*3,tcp_object=old['tcp_object'],heading_base=heading,
       support_normal_hint=[0,0,1],clearance_m=0.,preplace_offset_m=old['preplace_offset_m'],revision=old['revision'],center_uv_m=offset)
    if candidate['status']!='preview':continue
    row={'yaw_deg':yaw,'center_uv_m':offset};solves=[]
    for key in ['preplace_base_tcp','base_tcp']:
     goal=np.array(candidate[key])
     def error(q):
      t=model.forward(q);return np.r_[t[:3,3]-goal[:3,3],.08*Rotation.from_matrix(goal[:3,:3].T@t[:3,:3]).as_rotvec()]
     f=least_squares(error,seed,bounds=(model.lower_bounds,model.upper_bounds),max_nfev=140,ftol=1e-10,xtol=1e-10,gtol=1e-10)
     e=error(f.x);solves.append({'q':f.x.tolist(),'position_error_m':float(np.linalg.norm(e[:3])),'angle_error_rad':float(np.linalg.norm(e[3:])/.08)})
     if solves[-1]['position_error_m']>.0001 or solves[-1]['angle_error_rad']>np.deg2rad(.1):break
    row['solves']=solves;row['both_ik_solved']=len(solves)==2 and all(s['position_error_m']<=.0001 and s['angle_error_rad']<=np.deg2rad(.1) for s in solves);audit.append(row)
    if row['both_ik_solved']:
     score=float(np.linalg.norm(np.array(solves[0]['q'])-seed));success.append((score,candidate,row))
 report={'hardware_commands':0,'source':'historical_region_replay','tested_candidates':len(audit),'reachable_candidates':len(success),'candidates':audit}
 if success:
  score,candidate,row=min(success,key=lambda x:x[0]);candidate.update(request_local_attachment=old['request_local_attachment'],tcp_object=old['tcp_object'],source='historical_RGBD_region_IK_search_NOT_EXECUTABLE',selected_ik=row,execution_authorized=False)
  (p/'reachable_place_replay.json').write_text(json.dumps(candidate,indent=2));report['selected']=row
 (p/'reachable_selection_audit.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k!='candidates'}))
if __name__=='__main__':main()
