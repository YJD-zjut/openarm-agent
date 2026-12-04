"""Offline-only reviewed-path timing variant. No executable motor controller."""
from pathlib import Path
import sys,json,hashlib
import numpy as np
from scipy.interpolate import CubicSpline
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from controllers.serial_chain_kinematics import SerialChainKinematics
from position_code_math import intended_position_code
from prepare_mit_a_reentry import time_law

def main():
 src=ROOT/'results/mit_round1_20261105/paths_review/A.json';a=json.loads(src.read_text());kin=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');original=[x for x in a['samples'] if 52<=x['t']<=60];ts=np.array([x['t'] for x in original]);qs=np.array([x['q'] for x in original]);curve=CubicSpline(ts,qs);y=np.array([kin.forward(q)[1,3] for q in qs]);t5=float(np.interp(y[0]+.005,y,ts));q5=curve(t5);samples=[dict(x) for x in a['samples'] if x['t']<52];dt=.02;t=52.
 def move(start,end,duration,phase):
  nonlocal t
  for k in range(round(duration/dt)):
   u=k*dt/duration;s,_,_=time_law(u);q=curve(start+(end-start)*s)
   samples.append({'t':round(t+k*dt,8),'phase':phase,'q':q.tolist()})
  t+=duration
 def hold(q,duration,phase):
  nonlocal t
  for k in range(round(duration/dt)):samples.append({'t':round(t+k*dt,8),'phase':phase,'q':q.tolist()})
  t+=duration
 move(52,t5,4,'y_to5');hold(q5,12,'y5_forward_hold');move(t5,60,6,'y_5to20');hold(curve(60),12,'y20_hold');move(60,t5,6,'y_20to5');hold(q5,12,'y5_return_hold');move(t5,52,4,'y_5to0');hold(curve(52),12,'y0_final_hold');samples.append({'t':t,'phase':'y0_final_hold','q':curve(52).tolist()})
 q=np.array([x['q'] for x in samples]);v=np.gradient(q,dt,axis=0,edge_order=2);acc=np.gradient(v,dt,axis=0,edge_order=2);xyz=np.array([kin.forward(x)[:3,3] for x in q]);codes=np.array([[intended_position_code(float(v)) for v in row] for row in q]);peakv=np.max(abs(v),axis=0);peaka=np.max(abs(acc),axis=0)
 assert all(kin.within_limits(row,.02) for row in q);assert np.max(peakv)<=a['proposed_velocity_cap_rad_s']+1e-5;assert np.max(peaka)<=a['proposed_acceleration_cap_rad_s2']+1e-4
 assert np.array_equal(codes[[i for i,x in enumerate(samples) if x['phase']=='y5_forward_hold'][0]],codes[[i for i,x in enumerate(samples) if x['phase']=='y5_return_hold'][0]])
 d={'offline_only':True,'execution_allowed':False,'executor_prepared':False,'requires_new_user_motion_confirmation':True,'name':'A_H5_single_diagnostic','purpose':'Distinguish dynamic delay from retained direction/history difference at identical full7joint reference','source_A_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'duration_sec':t,'period_sec':dt,'nominal_Y_hold_mm':5,'designed_Y_hold_mm':float((kin.forward(q5)[1,3]-y[0])*1000),'paired_hold_sec':12,'paired_reference_codes':[intended_position_code(float(x)) for x in q5],'same_geometric_Y_joint_path':True,'timing_change_only':True,'no_gain_mode_velocity_FF_change':True,'peak_reference_velocity_rad_s':peakv.tolist(),'peak_reference_acceleration_rad_s2':peaka.tolist(),'original_reference_caps':{'velocity':a['proposed_velocity_cap_rad_s'],'acceleration':a['proposed_acceleration_cap_rad_s2']},'hard_limits_pass':True,'zero_velocity_at_internal_holds_by_time_law':True,'samples':samples,'not_ready_to_run_from_current_low_pose':True,'preconditions':['Fresh approved approach/start and holding checks, no staleA start replay','One exact same-reference pair in fullA path, fixedD415 measurement and immutable original gains','Camera uncertainty budget must resolve declared diagnostic difference; no unverified baseZ/TCP accuracy claims'],'decision_rule':'If settled same-reference forward/return proxy difference clearly exceeds measurement uncertainty, memoryless small-step Jacobian is unsupported. If it does not, one cycle still cannot establish repeated visual-servo readiness.','stop_rule':'Original joint/dynamic/reference/freshness/hold gates unchanged; any abnormality ends experiment, no retry or gain increase'}
 out=ROOT/'results/mit_diagnosis_20261109/A_H5_offline_design.json'
 with out.open('x') as f:json.dump(d,f,indent=2)
 print(json.dumps({k:d[k] for k in ['duration_sec','designed_Y_hold_mm','peak_reference_velocity_rad_s','peak_reference_acceleration_rad_s2','execution_allowed']},indent=2))

if __name__=='__main__':main()
