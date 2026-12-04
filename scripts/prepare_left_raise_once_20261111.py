"""Offline one moderate left raise with original control; no hardware sends."""
import json,sys,inspect,hashlib
from pathlib import Path
import numpy as np,PyKDL as kdl
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from prepare_mit_a_reentry import design
from controllers.serial_chain_kinematics import SerialChainKinematics
from calibration.homing_hardware import make_gravity_chain
from analyze_mit_tracking_offline import decode_command,decode_feedback
from mit_operating_monitor import OperatingPolicy
from position_code_math import intended_position_code,stable_position_command

def main():
 cap=ROOT/'results/mit_diagnosis_20261111/left_raise_binding_capture.jsonl';rows=[json.loads(l) for l in cap.open()];ref=[];actual=[]
 for j in range(1,8):
  v,t=(45,54) if j<=2 else (10,28) if j<=4 else (30,10);b=[decode_feedback(bytes.fromhex(r['data']),v,t,j) for r in rows if r['id']==16+j];c=[decode_command(bytes.fromhex(r['data']),v,t) for r in rows if r['id']==j];assert len(b)>100 and len(c)>100 and {r['state'] for r in b}=={1};assert np.ptp([r['q'] for r in b])<.003 and np.ptp([r['q'] for r in c])==0;assert {r['kp_code'] for r in c}=={[540,540,495,475,108,163,108][j-1]} and {r['kd_code'] for r in c}=={[2293,2129,1638,1474,655,573,491][j-1]} and {r['v_code'] for r in c}=={2047} and {r['ff_code'] for r in c}=={2047};ref.append(c[-1]['q']);actual.append(b[-1]['q'])
 ref=np.array(ref);actual=np.array(actual);goal=ref.copy();goal[0]=.5;goal[1]=-.1;goal[3]=1.
 kin=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','left');d=design(kin,ref,actual,goal,36,12);samples=d['samples']
 for r in samples:r['phase']='raise' if r['t']<36 else 'final_hold'
 ns={};exec(inspect.getsource(make_gravity_chain).replace('openarm_right_hand','openarm_left_hand'),dict(make_gravity_chain.__globals__),ns);chain=ns['make_gravity_chain'](ROOT/'generated/v10_bimanual_stock_gravity.urdf');solver=kdl.ChainDynParam(chain,kdl.Vector(0,0,-9.81));peak=np.zeros(7);gpeak=np.zeros(7);offset=actual-ref
 for r in samples[::10]:
  for pose in [np.array(r['q']),np.array(r['q'])+offset]:
   q,dq,ddq,g,c=kdl.JntArray(7),kdl.JntArray(7),kdl.JntArray(7),kdl.JntArray(7),kdl.JntArray(7);M=kdl.JntSpaceInertiaMatrix(7)
   for j in range(7):q[j]=pose[j];dq[j]=r['dq'][j];ddq[j]=r['ddq'][j]
   assert solver.JntToGravity(q,g)>=0 and solver.JntToCoriolis(q,dq,c)>=0 and solver.JntToMass(q,M)>=0;peak=np.maximum(peak,[abs(g[j]+c[j]+sum(M[j,h]*ddq[h] for h in range(7))) for j in range(7)]);gpeak=np.maximum(gpeak,[abs(g[j]) for j in range(7)])
 assert max(gpeak/np.array([66,66,60.5,58.08,13.2,20,13.2]))<.05
 for r in samples:
  for q in r['q']:assert int((stable_position_command(q)+12.5)/25*65535)==intended_position_code(q)
 files=['scripts/run_left_raise_once_20261111.py','scripts/left_can_receiver_process.py','scripts/collect_can_dual_timestamps.py','scripts/mit_reviewed_speed_policy.py','scripts/mit_operating_monitor.py','scripts/mit_position_window_review.py','scripts/position_code_math.py','generated/v10_bimanual_stock_gravity.urdf'];sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
 p={'kind':'left_raise_once','offline_only':True,'execution_allowed':False,'maximum_executions':1,'duration_sec':48,'motion_sec':36,'hold_sec':12,'start_reference':ref.tolist(),'start_actual':actual.tolist(),'target_reference':goal.tolist(),'samples':samples,'runtime_policy':OperatingPolicy(reported_speed_stop_rad_s=.35).to_dict(),'source_sha256':{f:sha(ROOT/f) for f in files},'executor_sha256':sha(ROOT/files[0]),'capture_sha256':sha(cap),'initial_error_preserved':True,'joint_delta_deg':np.degrees(goal-ref).tolist(),'peak_ref_speed':max(d['peak_velocity_rad_s']),'peak_ref_acceleration':max(d['peak_acceleration_rad_s2']),'model_torque_peak_Nm':peak.tolist(),'model_gravity_over_Kp_peak_rad':(gpeak/np.array([66,66,60.5,58.08,13.2,20,13.2])).tolist(),'start_actual_FK_xyz_m':kin.forward(actual)[:3,3].tolist(),'goal_reference_FK_xyz_m':kin.forward(goal)[:3,3].tolist(),'KP_KD_FF_unchanged':True,'additional_passive_hold_sec':10,'fresh_live_preflight_required':True}
 out=ROOT/'results/mit_diagnosis_20261111/left_raise_plan';out.mkdir(exist_ok=False);(out/'plan.json').write_text(json.dumps(p,indent=2));(out/'offline_validation.json').write_text(json.dumps({'passed':True,'geometry_dynamics_encoding_passed':True,'plan_sha256':sha(out/'plan.json'),'motion_performed':False},indent=2));print(json.dumps({k:v for k,v in p.items() if k not in ['samples','source_sha256']},indent=2));print('PLAN_SHA256',sha(out/'plan.json'))
if __name__=='__main__':main()
