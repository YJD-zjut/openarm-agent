"""Bind approved offline H5 geometry to a newly captured stable A state."""
import argparse,json,hashlib,sys
from pathlib import Path
import numpy as np,PyKDL as kdl
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from calibration.homing_hardware import make_gravity_chain
from controllers.serial_chain_kinematics import SerialChainKinematics
from position_code_math import intended_position_code

def main():
 p=argparse.ArgumentParser();p.add_argument('--base-plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();plan=json.loads(a.base_plan.read_text());source=ROOT/'results/mit_diagnosis_20261109/A_H5_offline_design.json';trajectory=json.loads(source.read_text());q=np.array([r['q'] for r in trajectory['samples']]);state=np.array(plan['start_actual_rad']);ref=np.array(plan['start_reference_rad']);offset=state-ref;kin=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
 assert trajectory['duration_sec']==120 and np.allclose(q[0],ref) and np.allclose(q[-1],ref)
 assert all(kin.within_limits(pose,.02) and kin.within_limits(pose+offset,.02) for pose in q)
 dt=trajectory['period_sec'];assert np.allclose(np.diff([x['t'] for x in trajectory['samples']]),dt);v=np.gradient(q,dt,axis=0,edge_order=2);acc=np.gradient(v,dt,axis=0,edge_order=2)
 assert np.max(abs(v))<=trajectory['original_reference_caps']['velocity']+1e-5 and np.max(abs(acc))<=trajectory['original_reference_caps']['acceleration']+1e-4
 phases=list(dict.fromkeys(x['phase'] for x in trajectory['samples']));holds={}
 for ph in ['y5_forward_hold','y5_return_hold']:
  rows=[x for x in trajectory['samples'] if x['phase']==ph];codes=[[intended_position_code(float(y)) for y in x['q']] for x in rows];assert len(rows)==600 and all(x==codes[0] for x in codes);holds[ph]=codes[0]
 assert holds['y5_forward_hold']==holds['y5_return_hold']
 chain=make_gravity_chain(ROOT/'generated/v10_bimanual_stock_gravity.urdf');solver=kdl.ChainDynParam(chain,kdl.Vector(0,0,-9.81));peak=np.zeros(7)
 for row in q[::5]:
  for pose in [row,row+offset]:
   qa,tau=kdl.JntArray(7),kdl.JntArray(7)
   for j in range(7):qa[j]=float(pose[j])
   assert solver.JntToGravity(qa,tau)>=0;peak=np.maximum(peak,np.abs([tau[j]*.75 for j in range(7)]))
 assert np.all(peak<=[6,6,3.5,3.5,2,1.5,1.5])
 plan.update(trajectory_name='A_H5',trajectory_a_source=str(source.relative_to(ROOT)),trajectory_a_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),duration_sec=120.,trial_id='A_H5_D415_20261109_01',trial_role='same_reference_diagnostic',same_reference_hold_diagnostic=True,paired_hold_codes=holds,gravity_peak_requested_sdk=peak.tolist(),reference_lower_rad=q.min(axis=0).tolist(),reference_upper_rad=q.max(axis=0).tolist(),executor_script='scripts/run_fixed_A_H5_once.py')
 plan['executor_sha256']=hashlib.sha256((ROOT/plan['executor_script']).read_bytes()).hexdigest();plan['conditions'].update(duration_sec=120.,trajectory_sha256=plan['trajectory_a_sha256'],phase_schema=phases,diagnostic='same7joint_reference_forward_return_12s_holds')
 plan['base_A_plan_source']=str(a.base_plan);plan['base_A_plan_sha256']=hashlib.sha256(a.base_plan.read_bytes()).hexdigest()
 with a.output.open('x') as f:json.dump(plan,f,indent=2)
 print(json.dumps({'plan':str(a.output),'sha256':hashlib.sha256(a.output.read_bytes()).hexdigest(),'gravity_peak':peak.tolist(),'paired_codes':holds},indent=2))

if __name__=='__main__':main()
