"""Offline finite left-Y outcome: same-reference history and load evidence."""
import json,inspect,sys,hashlib
from pathlib import Path
import numpy as np,PyKDL as kdl
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from calibration.homing_hardware import make_gravity_chain

def main():
 folder=ROOT/'results/mit_diagnosis_20261111';x=json.loads((folder/'left_Y_gravity_metrics.json').read_text());tails=x['left_hold_tails'];ss=[r for r in x['snapshots'] if r['phase']!='preflight'];q=np.array([r['actual_rad'] for r in ss]);ref=np.array([r['command_rad'] for r in ss]);err=ref-q;xyz=np.array([r['actual_model_xyz_m'] for r in ss]);initial=np.array(tails['initial_hold']['actual_FK_mean_m']);delta=(xyz-initial)*1000
 ns={};exec(inspect.getsource(make_gravity_chain).replace('openarm_right_hand','openarm_left_hand').replace('Stock right','Stock left'),dict(make_gravity_chain.__globals__),ns);chain=ns['make_gravity_chain'](ROOT/'generated/v10_bimanual_stock_gravity.urdf');solver=kdl.ChainDynParam(chain,kdl.Vector(0,0,-9.81));loads={}
 for phase in ['y5_out_hold','y20_back_hold']:
  item=tails[phase];qa,tau=kdl.JntArray(7),kdl.JntArray(7)
  for j in range(7):qa[j]=item['actual_q_mean'][j]
  assert solver.JntToGravity(qa,tau)>=0
  b=[r for r in ss if r['phase']==phase];end=b[-1]['t'];b=[r for r in b if r['t']>=end-10];kp=np.array(b[-1]['kp']);error=np.array(item['command_q_mean'])-item['actual_q_mean'];loads[phase]={'q_mean':item['actual_q_mean'],'error_rad':error.tolist(),'P_term_sdk':(kp*error).tolist(),'mean_FF_sdk':np.mean([r['feedforward_sdk'] for r in b],axis=0).tolist(),'P_plus_FF_sdk':(kp*error+np.mean([r['feedforward_sdk'] for r in b],axis=0)).tolist(),'model_gravity_Nm':[tau[j] for j in range(7)],'mean_feedback_effort_sdk':np.mean([r['reported_effort_sdk'] for r in b],axis=0).tolist()}
 timing={}
 for phase in ['y5_out','y20_out','y20_back','y5_back']:
  b=[r for r in ss if r['phase']==phase];entries=[]
  for j in range(7):
   dr=b[-1]['command_rad'][j]-b[0]['command_rad'][j];direction=np.sign(dr);threshold=max(abs(dr)*.1,.001);rt=next((r['t'] for r in b if direction*(r['command_rad'][j]-b[0]['command_rad'][j])>=threshold),None);at=next((r['t'] for r in b if direction*(r['actual_rad'][j]-b[0]['actual_rad'][j])>=threshold),None)
   entries.append({'joint':j+1,'excited':abs(dr)>=.01,'command_threshold_time':rt,'actual_threshold_time':at,'signed_threshold_difference_sec':None if rt is None or at is None else at-rt,'interpretation':'threshold timing only, not causal actuator delay; negative values retained'})
  timing[phase]=entries
 raw=ROOT/'logs/left_Y_gravity_20261111_01/raw_can.jsonl';rr=[json.loads(l) for l in raw.open()];gaps={}
 for j in range(1,8):
  b=[r for r in rr if r['id']==16+j];gaps[str(j)]={'max_host_gap_ms':max((v['t']-u['t'])*1000 for u,v in zip(b,b[1:])),'max_kernel_gap_ms':max((v['kernel_realtime_ns']-u['kernel_realtime_ns'])/1e6 for u,v in zip(b,b[1:]))}
 result={'valid_complete_single_trial':True,'repeatability_validated':False,'physical_TCP_accuracy_validated':False,'task':x['task_diagnostic'],'first5_actual_increment_mm':((np.array(tails['y5_out_hold']['actual_FK_mean_m'])-initial)*1000).tolist(),'whole_trial_RMSE_rad':np.sqrt(np.mean(err**2,axis=0)).tolist(),'whole_trial_max_abs_error_rad':np.max(abs(err),axis=0).tolist(),'process_max_unintended_XZ_abs_mm':np.max(abs(delta[:,[0,2]]),axis=0).tolist(),'same5_rad_difference_deg':np.degrees(x['task_diagnostic']['same5mm_reference_actual_difference_rad']).tolist(),'same5_FK_residual_norm_mm':float(np.linalg.norm(x['task_diagnostic']['same5mm_reference_FK_difference_mm'])),'return_FK_residual_norm_mm':float(np.linalg.norm(x['task_diagnostic']['return_FK_difference_mm'])),'paired_load_evidence':loads,'threshold_timing':timing,'feedback_gap':gaps,'raw_sha256':hashlib.sha256(raw.read_bytes()).hexdigest()}
 (folder/'left_Y_gravity_outcome_summary.json').write_text(json.dumps(result,indent=2))
 import matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
 fig,ax=plt.subplots(3,1,figsize=(10,9),layout='constrained');t=np.array([r['t'] for r in ss]);t-=t[0];cmdxyz=np.array([r['command_model_xyz_m'] for r in ss]);cmdy=(cmdxyz[:,1]-cmdxyz[0,1])*1000
 ax[0].plot(t,cmdy,'--',label='Reference Y increment (FK)');ax[0].plot(t,delta[:,1],label='Actual Y increment (encoder FK)');ax[0].set(ylabel='Y change (mm)',title='Left arm with gravity FF: endpoint overshoot and history dependence');ax[0].legend()
 ax[1].plot(t,delta[:,0],label='Actual X');ax[1].plot(t,delta[:,2],label='Actual Z');ax[1].set(ylabel='Unintended change (mm)');ax[1].legend()
 for j in [1,3,5]:ax[2].plot(t,np.degrees(err[:,j]),label=f'J{j+1} ref - actual')
 ax[2].set(xlabel='Time from initial hold (s)',ylabel='Joint error (deg)');ax[2].legend();fig.savefig(folder/'left_Y_gravity_tracking.png',dpi=150)
 print(json.dumps({k:v for k,v in result.items() if k not in ['threshold_timing','paired_load_evidence']},indent=2));print('J2 paired load',json.dumps({p:{k:v[1] for k,v in a.items()} for p,a in loads.items()}))
if __name__=='__main__':main()
