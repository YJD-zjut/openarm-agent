"""Offline left Y plan from observed retained reference, never resets error."""
import json,sys,inspect,hashlib
from pathlib import Path
import numpy as np,PyKDL as kdl
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from controllers.serial_chain_kinematics import SerialChainKinematics
from analyze_mit_tracking_offline import decode_command,decode_feedback
from calibration.homing_hardware import make_gravity_chain
from mit_operating_monitor import OperatingPolicy

def main():
 cap=ROOT/'results/mit_diagnosis_20261111/left_Y_gravity_binding.jsonl';out=ROOT/'results/mit_diagnosis_20261111/left_Y_gravity_plan';assert not out.exists();rows=[json.loads(l) for l in cap.open()];start=[];actual=[]
 for j in range(1,8):
  v,t=(45,54) if j<=2 else (10,28) if j<=4 else (30,10);b=[];c=[]
  for r in rows:
   d=bytes.fromhex(r['data'])
   if len(d)!=8:continue
   if r['id']==j+16 and d[0]&15==j and not(d[1]==0 and d[2] in (0x33,0x55)):b.append(decode_feedback(d,v,t,j))
   elif r['id']==j and d[:7]!=b'\xff'*7:c.append(decode_command(d,v,t))
  assert len(b)>100 and len(c)>100 and {r['state'] for r in b}=={1};assert np.ptp([r['q'] for r in b])<.003 and np.ptp([r['q'] for r in c])==0
  assert {r['kp_code'] for r in c}=={[540,540,495,475,108,163,108][j-1]} and {r['kd_code'] for r in c}=={[2293,2129,1638,1474,655,573,491][j-1]};assert {r['v_code'] for r in c}=={2047}
  start.append(c[-1]['q']);actual.append(b[-1]['q'])
 start=np.array(start);actual=np.array(actual);offset=actual-start;assert abs(offset).max()<.06
 k=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','left');assert k.within_limits(start,.02) and k.within_limits(actual,.02);T=k.forward(start);waypoints={0:start};previous=start
 for mm in range(1,21):
  target=T[:3,3]+[0,mm*.001,0]
  def fun(q):
   F=k.forward(q);return np.r_[10*(F[:3,3]-target),Rotation.from_matrix(T[:3,:3].T@F[:3,:3]).as_rotvec(),.001*(q-previous)]
  opt=least_squares(fun,previous,bounds=(k.lower_bounds+.02,k.upper_bounds-.02),max_nfev=300,xtol=1e-11,ftol=1e-11,gtol=1e-11);assert np.linalg.norm(k.forward(opt.x)[:3,3]-target)<.00005;waypoints[mm]=opt.x;previous=opt.x
 samples=[];elapsed=0
 for phase,a,b,d in [('initial_hold',0,0,12),('forward5',0,5,4),('forward5_hold',5,5,24),('forward20',5,20,6),('end20_hold',20,20,12),('return5',20,5,6),('return5_hold',5,5,24),('return0',5,0,4),('final_hold',0,0,12)]:
  for t in np.arange(0,d,.02):
   u=t/d;s=10*u**3-15*u**4+6*u**5;mm=a+(b-a)*s;i=min(int(np.floor(mm)),19);q=waypoints[i]+(mm-i)*(waypoints[i+1]-waypoints[i]);samples.append({'t':round(float(elapsed+t),8),'phase':phase,'q':q.tolist(),'nominal_y_mm':float(mm)})
  elapsed+=d
 samples.append({'t':104.,'phase':'final_hold','q':start.tolist(),'nominal_y_mm':0})
 Q=np.array([r['q'] for r in samples]);V=np.gradient(Q,.02,axis=0);A=np.gradient(V,.02,axis=0);assert abs(V).max()<.05 and abs(A).max()<.02
 for q in np.vstack((Q,Q+offset)):assert k.within_limits(q,.02)
 codes=np.floor((Q+12.5)/25*65535).astype(int);assert np.max(abs(np.diff(codes,axis=0)))*25/65535/.02<.05
 xyz=np.array([k.forward(q)[:3,3] for q in Q]);expected=T[:3,3]+np.array([[0,r['nominal_y_mm']*.001,0] for r in samples]);fkerr=np.max(abs(xyz-expected),axis=0);assert max(fkerr)<.00005
 forward=np.array([r['q'] for r in samples if r['phase']=='forward5_hold']);back=np.array([r['q'] for r in samples if r['phase']=='return5_hold']);assert np.array_equal(forward,back)
 ns={};exec(inspect.getsource(make_gravity_chain).replace('openarm_right_hand','openarm_left_hand').replace('Stock right','Stock left'),dict(make_gravity_chain.__globals__),ns);chain=ns['make_gravity_chain'](ROOT/'generated/v10_bimanual_stock_gravity.urdf');solver=kdl.ChainDynParam(chain,kdl.Vector(0,0,-9.81));peak=np.zeros(7);ffpeak=np.zeros(7)
 for i in range(0,len(Q),10):
  for pose in (Q[i],Q[i]+offset):
   qa,dq,ddq,g,c,total=kdl.JntArray(7),kdl.JntArray(7),kdl.JntArray(7),kdl.JntArray(7),kdl.JntArray(7),kdl.JntArray(7);M=kdl.JntSpaceInertiaMatrix(7)
   for j in range(7):qa[j]=pose[j];dq[j]=V[i,j];ddq[j]=A[i,j]
   assert solver.JntToGravity(qa,g)>=0 and solver.JntToCoriolis(qa,dq,c)>=0 and solver.JntToMass(qa,M)>=0
   tau=np.array([g[j]+c[j]+sum(M[j,h]*ddq[h] for h in range(7)) for j in range(7)]);peak=np.maximum(peak,abs(tau));ffpeak=np.maximum(ffpeak,[abs(g[j]*.75) for j in range(7)])
 assert np.all(ffpeak<=[6,6,3.5,3.5,2,1.5,1.5]);assert np.all(peak<[54,54,28,28,10,10,10]);sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest();sources=['scripts/run_left_Y_gravity_once_20261111.py','scripts/collect_can_dual_timestamps.py','scripts/mit_reviewed_speed_policy.py','scripts/mit_operating_monitor.py','scripts/mit_position_window_review.py','generated/v10_bimanual_stock_gravity.urdf','scripts/position_code_math.py','scripts/left_can_receiver_process.py','generated/stage3_left_gravity_match_20261111/staging/gravity_match_node','generated/stage3_left_gravity_match_20261111/staging/gravity_match_node.cpp']
 p={'kind':'left_Y_gravity_once','offline_only':True,'execution_allowed':False,'maximum_executions':1,'duration_sec':104,'motion_sec':20,'hold_sec':84,'start_reference':start.tolist(),'start_actual':actual.tolist(),'initial_reference_error':(-offset).tolist(),'samples':samples,'source_sha256':{s:sha(ROOT/s) for s in sources},'executor_sha256':sha(ROOT/sources[0]),'capture_sha256':sha(cap),'runtime_policy':OperatingPolicy(reported_speed_stop_rad_s=.35).to_dict(),'normal_hard_limits_pass':True,'no_boundary_exception':True,'peak_ref_speed':float(abs(V).max()),'peak_ref_acceleration':float(abs(A).max()),'reference_FK_design_max_error_mm':(fkerr*1000).tolist(),'model_dynamic_torque_peak_Nm':peak.tolist(),'model_torque_sample_stride':10,'post_capture_live_recheck_required':True,'camera_required':False,'encoder_parameter_reads':False,'gravity_FF_changed':False,'KP_KD_changed':False,'initial_error_preserved':True,'additional_passive_hold_sec':10}
 qa,tau=kdl.JntArray(7),kdl.JntArray(7)
 for j in range(7):qa[j]=actual[j]
 assert solver.JntToGravity(qa,tau)>=0
 p.update(model_FF_peak_sdk=ffpeak.tolist(),gravity_bridge_PID=13887,gravity_scale=.75,start_expected_FF_sdk=[tau[j]*.75 for j in range(7)],initial_FF_tolerance_sdk=(np.array([108,108,56,56,20,20,20])/4095*2).tolist(),comparability='New raised posture validation, not matched low-pose FF on/off comparison')
 p.update(initial_wire_codes_preserved=True,persistent_once_claim_required=True,per_hold_stationary_gate={'tail_duration_sec':10,'max_position_span_rad':.003,'stop_before_next_motion_if_failed':True})
 out.mkdir();(out/'plan.json').write_text(json.dumps(p,indent=2));print(json.dumps({key:value for key,value in p.items() if key not in ['samples','source_sha256']},indent=2));print('PLAN_SHA256',sha(out/'plan.json'))
if __name__=='__main__':main()
