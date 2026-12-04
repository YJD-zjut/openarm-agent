"""Offline replay and plan checks only. Never starts a hardware executor."""
import json,hashlib,sys,struct
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from mit_reviewed_speed_policy import ReviewedSpeedMonitor
from position_code_math import stable_position_command,intended_position_code
from analyze_mit_tracking_offline import decode_feedback

def main():
 path=ROOT/'results/mit_diagnosis_20261111/left_Y_gravity_plan/plan.json';p=json.loads(path.read_text());report={'offline_only':True,'passed':False}
 for f,h in p['source_sha256'].items():assert hashlib.sha256((ROOT/f).read_bytes()).hexdigest()==h,f
 assert p['maximum_executions']==1 and p['duration_sec']==104 and p['normal_hard_limits_pass'] and p['no_boundary_exception'];Q=np.array([r['q'] for r in p['samples']]);assert np.array_equal(Q[0],Q[-1]);assert np.all(np.diff([r['t'] for r in p['samples']])>0)
 expected=np.array([[intended_position_code(q) for q in r] for r in Q]);stable=np.array([[int((stable_position_command(q)+12.5)/25*65535) for q in r] for r in Q]);assert np.array_equal(expected,stable),'Stable command changes intended wire code'
 # The SDK may store a float input: half-bin centering must survive float32.
 stable32=np.array([[int((float(np.float32(stable_position_command(q)))+12.5)/25*65535) for q in r] for r in Q]);assert np.array_equal(expected,stable32)
 a=expected[[r['phase']=='forward5_hold' for r in p['samples']]];b=expected[[r['phase']=='return5_hold' for r in p['samples']]];assert np.array_equal(a,b)
 m=ReviewedSpeedMonitor();count=0;halt=[]
 for l in (ROOT/'results/mit_diagnosis_20261111/left_dual_timestamps_01.jsonl').open():
  r=json.loads(l);j=r['id']-16;d=bytes.fromhex(r['data'])
  if 1<=j<=7 and len(d)==8 and d[0]&15==j:
   v,t=(45,54) if j<=2 else (10,28) if j<=4 else (30,10);x=decode_feedback(d,v,t,j);count+=1;e=m.observe(j,r['host_monotonic_ns']/1e9,x['q'],x['v'],x['state'],'settled',count)
   if e['decision']=='halt':halt.append(e)
 assert not halt,halt[:1]
 # Fault cases must remain stops with unchanged policy; never waive a pairing gap.
 for fault in ['disabled','speed','gap','position']:
  m=ReviewedSpeedMonitor()
  for n in range(20):assert m.observe(1,100+n*.01,0,0,1,'test',n)['decision']!='halt'
  t=100.20;q=v=0;state=1
  if fault=='disabled':state=0
  elif fault=='speed':v=.36
  elif fault=='gap':t=100.24
  else:q=.1
  assert m.observe(1,t,q,v,state,'test',20)['decision']=='halt',fault
 report.update(passed=True,plan_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),replay_feedback_frames=count,replay_halts=len(halt),fault_rejections=['disabled','speed','gap','position'],stable_wire_codes_float64_and_float32=True,same5mm_hold_codes_exact=True,reference_joint_amplitude_deg=np.degrees(np.ptp(Q,axis=0)).tolist(),meaning='Offline software and trajectory validation only; no hardware motion performed or approved by this script.')
 out=path.parent/'offline_validation.json';assert not out.exists();out.write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=='__main__':main()
