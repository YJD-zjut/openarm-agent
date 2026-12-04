"""Offline left-side tracking and paired-hold metrics, reusing fixed-trial evaluator."""
import argparse,json,sys
from pathlib import Path
import numpy as np
from evaluate_mit_fixed_trial import evaluate,encoding_profile
from analyze_whole_arm_sync import snapshots
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics
PHASE={'forward5':'y5_out','forward5_hold':'y5_out_hold','forward20':'y20_out','end20_hold':'y20_out_hold','return5':'y20_back','return5_hold':'y20_back_hold','return0':'y5_back','final_hold':'y5_back_hold','entry':'motion','abort_hold':'post_publish'}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--raw',type=Path,required=True);ap.add_argument('--ranges',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args();assert not a.output.exists();rows=[json.loads(l) for l in a.raw.open()]
 for r in rows:r['phase']=PHASE.get(r['phase'],r['phase'])
 ranges=encoding_profile(json.loads(a.ranges.read_text()));kin=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','left');result=evaluate(rows,ranges,kin);ss,rejected=snapshots(rows,ranges,period=.02,max_age=.025)
 def tail(phase):
  b=[s for s in ss if s['phase']==phase]
  if not b:return None
  end=b[-1]['t'];b=[s for s in b if s['t']>=end-10]
  if b[-1]['t']-b[0]['t']<9.8:return None
  q=np.array([s['actual_rad'] for s in b]);r=np.array([s['command_rad'] for s in b]);xyz=np.array([kin.forward(x)[:3,3] for x in q]);return {'actual_q_mean':q.mean(axis=0).tolist(),'command_q_mean':r.mean(axis=0).tolist(),'actual_q_span':np.ptp(q,axis=0).tolist(),'command_q_span':np.ptp(r,axis=0).tolist(),'actual_FK_mean_m':xyz.mean(axis=0).tolist(),'max_axis_FK_span_mm':(np.ptp(xyz,axis=0)*1000).tolist(),'actual_FK_Z_span_mm':float(np.ptp(xyz[:,2])*1000)}
 tails={p:tail(p) for p in ['initial_hold','y5_out_hold','y20_out_hold','y20_back_hold','y5_back_hold']};result['left_hold_tails']=tails;result['Y_complete_for_diagnosis']=all(t is not None for t in tails.values());result['side']='left';result['physical_TCP_accuracy_claim']=False
 if result['Y_complete_for_diagnosis']:
  init,fw,end,bk,final=[tails[p] for p in tails];result['task_diagnostic']={'actual_Y_outbound_mm':(end['actual_FK_mean_m'][1]-init['actual_FK_mean_m'][1])*1000,'nominal_Y_mm':20,'same5mm_reference_actual_difference_rad':(np.array(bk['actual_q_mean'])-fw['actual_q_mean']).tolist(),'same5mm_reference_FK_difference_mm':((np.array(bk['actual_FK_mean_m'])-fw['actual_FK_mean_m'])*1000).tolist(),'same5mm_command_mean_difference_rad':(np.array(bk['command_q_mean'])-fw['command_q_mean']).tolist(),'return_FK_difference_mm':((np.array(final['actual_FK_mean_m'])-init['actual_FK_mean_m'])*1000).tolist(),'outbound_Z_change_mm':(end['actual_FK_mean_m'][2]-init['actual_FK_mean_m'][2])*1000}
 a.output.write_text(json.dumps(result,indent=2));print(json.dumps({'side':result['side'],'Y_complete_for_diagnosis':result['Y_complete_for_diagnosis'],'phases':list(result['phases']) if 'phases' in result else list(tails)},indent=2))
if __name__=='__main__':main()
