"""Offline receive-gap and quasi-static load review; no robot I/O."""
import sys,json,inspect,hashlib
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from calibration.homing_hardware import make_gravity_chain
import PyKDL as kdl

def main():
 src=ROOT/'logs/left_comparison_entry_20261111_01';out=ROOT/'results/mit_diagnosis_20261111/left_gap_review';out.mkdir(exist_ok=False)
 rows=[json.loads(l) for l in (src/'raw_can.jsonl').open()];events=[json.loads(l) for l in (src/'monitor_events.jsonl').open()];halt=next(e for e in events if e.get('decision')=='halt');t=halt['current']['t'];win=[r for r in rows if t-.08<=r['t']<=t+.08];stats={}
 for i in list(range(1,8))+list(range(17,24)):
  rr=[r for r in win if r['id']==i];gaps=[(b['t']-a['t'],a['t'],b['t']) for a,b in zip(rr,rr[1:])];stats[str(i)]={'max_gap_sec':max(gaps,default=None),'count':len(rr)}
 globalgaps=[{'gap':b['t']-a['t'],'before':a['t'],'after':b['t'],'before_id':a['id'],'after_id':b['id']} for a,b in zip(win,win[1:])];largest=sorted(globalgaps,key=lambda g:g['gap'],reverse=True)[:6]
 largestgap=largest[0];after=[r for r in win if largestgap['after']<=r['t']<largestgap['after']+.001]
 result={'offline_only':True,'first_halt':halt,'near_event_per_CAN_ID':stats,'largest_global_receive_gaps':largest,'frames_in_first_ms_after_largest_gap':len(after),'ids_in_first_ms_after_largest_gap':[r['id'] for r in after],'limitations':['All timestamps are user-space receive times, not bus or kernel arrival stamps.','Simultaneous gaps and bursts support shared scheduling/observation interruption but cannot exclude upstream shared driver/CAN interruption.','No live gate change or retry is justified by this offline result.']}
 tailstart=rows[-1]['t']-6;qs=[];cs=[];efforts=[]
 for j in range(1,8):
  b=[r['decoded'] for r in rows if r.get('kind')=='actual' and r['joint']==j and r['t']>=tailstart];c=[r['decoded'] for r in rows if r.get('kind')=='command' and r['joint']==j and r['t']>=tailstart];qs.append(float(np.mean([r['q'] for r in b])));cs.append(c[-1]);efforts.append(float(np.mean([r['effort'] for r in b])))
 ns={};exec(inspect.getsource(make_gravity_chain).replace('openarm_right_hand','openarm_left_hand').replace('Stock right','Stock left'),dict(make_gravity_chain.__globals__),ns);chain=ns['make_gravity_chain'](ROOT/'generated/v10_bimanual_stock_gravity.urdf');solver=kdl.ChainDynParam(chain,kdl.Vector(0,0,-9.81));qa,tau=kdl.JntArray(7),kdl.JntArray(7)
 for j in range(7):qa[j]=qs[j]
 assert solver.JntToGravity(qa,tau)>=0
 loads={}
 for j in range(7):
  c=cs[j];error=c['q']-qs[j];loads[str(j+1)]={'position_error_rad':error,'P_term_sdk':c['kp']*error,'model_gravity_Nm':tau[j],'model_gravity_over_Kp_rad':tau[j]/c['kp'],'SDK_effort_mean':efforts[j],'transmitted_FF_sdk':c['ff'],'P_minus_model_gravity':c['kp']*error-tau[j]}
 result['static_tail']=loads;result['raw_sha256']=hashlib.sha256((src/'raw_can.jsonl').read_bytes()).hexdigest();(out/'review.json').write_text(json.dumps(result,indent=2))
 import matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
 fig,axes=plt.subplots(2,1,figsize=(10,7),layout='constrained')
 for i in range(1,8):
  rr=[r for r in win if r['id']==i];axes[0].plot([(r['t']-t)*1000 for r in rr],[i]*len(rr),'|',label=f'J{i} command')
  rr=[r for r in win if r['id']==16+i];axes[0].plot([(r['t']-t)*1000 for r in rr],[i+.25]*len(rr),'x',markersize=3)
 axes[0].set(xlabel='Host receive time relative to stop event (ms)',ylabel='Joint; | command, x feedback',title='Shared receive gap and packet burst; no kernel timestamps')
 for j in [1,4,7]:
  rr=[r for r in rows if r.get('kind')=='actual' and r['joint']==j];q0=rr[0]['decoded']['q'];axes[1].plot([r['t']-rows[0]['t'] for r in rr],[(r['decoded']['q']-q0)*180/np.pi for r in rr],label=f'J{j} actual change')
 rr=[r for r in rows if r.get('kind')=='command' and r['joint']==4];q0=rr[0]['decoded']['q'];axes[1].plot([r['t']-rows[0]['t'] for r in rr],[(r['decoded']['q']-q0)*180/np.pi for r in rr],'--',label='J4 reference change');axes[1].axvline(t-rows[0]['t'],color='k',linestyle=':');axes[1].set(xlabel='Capture time (s)',ylabel='Position change (deg)',title='Entry and retained-reference holding');axes[1].legend();fig.savefig(out/'gap_and_tracking.png',dpi=160)
 print(json.dumps({'gaps':stats,'largest_global':largest[:2],'burst_frames':len(after),'J4_static':loads['4']},indent=2))
if __name__=='__main__':main()
