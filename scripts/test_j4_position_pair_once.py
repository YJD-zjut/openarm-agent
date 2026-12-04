#!/usr/bin/env python3
"""One +1deg J4 probe with frozen Cartesian state; no automatic return/retry."""
import argparse,json,time,csv,subprocess,signal,hashlib
from pathlib import Path
import numpy as np,yaml
from j4_terminal_test import ROOT,driver,static,latest,validate,nominal_bin_centres,position_codes,read_rows,save
from test_cartesian_X5_shared_state import resume,STATE,J4_STATE,BINARY

def reference(wire):
 t=np.linspace(0,27,1351);q=np.tile(nominal_bin_centres(wire),(len(t),1));s=np.clip((t-12)/3,0,1);q[:,3]+=np.radians(1)*s**3*(10+s*(-15+6*s));validate(t,q);return t,q

def main():
 ap=argparse.ArgumentParser();g=ap.add_mutually_exclusive_group(required=True);g.add_argument('--test',action='store_true');g.add_argument('--self-test',action='store_true');a=ap.parse_args()
 if a.self_test:
  w=position_codes(np.array([-.0345,.047,.075,.0433,-.097,-.041,-.084]))*25/65535-12.5;t,q=reference(w);c=np.linspace(-.01,.01,7);f=np.linspace(-.02,.02,7);n=q-c+.06*f
  assert np.array_equal(position_codes(n[0]+c-.06*f),position_codes(w));assert abs(q[-1,3]-q[0,3]-np.radians(1))<1e-12;assert np.array_equal(q[:,[0,1,2,4,5,6]],np.tile(q[0,[0,1,2,4,5,6]],(len(t),1)))
  print('PASS offline: first wire codes, frozen-state reconstruction, J4-only +1deg path, limits/dynamics; no CAN');return
 out=ROOT/'logs'/('j4_pair_once_'+time.strftime('%Y%m%d_%H%M%S'));out.mkdir(exist_ok=False);print('LOG_DIR='+str(out),flush=True)
 pid=driver();seal=json.loads((ROOT/'generated/j4_terminal_test/shared_binary_manifest.json').read_text());assert hashlib.sha256(BINARY.read_bytes()).hexdigest()==seal['sha256']
 # Fresh read pair includes driver, retained-state and static checks. No reads during motion.
 def snapshot(label):
  dirs=set((ROOT/'logs').glob('j4_pair_'+label+'_*'))
  subprocess.run(['python3',str(ROOT/'scripts/j4_position_pair_snapshot.py'),'--read','--label',label],check=True,cwd=ROOT)
  new=set((ROOT/'logs').glob('j4_pair_'+label+'_*'))-dirs;assert len(new)==1;return new.pop()
 before=snapshot('before');save(out/'before.json',{'directory':str(before)})
 b=json.loads((before/'binding.json').read_text());assert b['driver_pid']==pid
 wire=np.array(b['wire_q']);corr=np.array(b['correction_q']);filt=np.array(b['filtered_velocity_q']);t,q=reference(wire)
 assert abs(q-np.array(b['actual_q'])).max()<.06
 ref=out/'reference.csv'
 with ref.open('w') as h:
  w=csv.writer(h,lineterminator="\n");w.writerow(['time_s']+[f'q{j}' for j in range(1,8)]);w.writerows(zip(t,*q.T))
 params=yaml.safe_load((ROOT/'results/J4_start_ff_20261113/candidate_BOUND.yaml').read_text());p=params['cartesian_position_outer_loop']['ros__parameters'];p.update(mode='open',execute=True,deadband_mm=2.,reference_csv=str(ref),expected_initial_actual=b['actual_q'],expected_retained_reference=b['wire_q'],initial_correction_rad=[0.]*7,initial_filtered_velocity_rad_s=[0.]*7,j4_start_ff_enabled=False,j4_hold_outer_enabled=False,j4_hold_initial_correction_rad=0.,j4_return_withdraw_enabled=False,j4_initial_withdraw_start_s=-1.,hold_seconds=0.,seed_first_command=True)
 # Open mode here sends the already compensated reference. Original outer states
 # remain frozen externally, not erased; reconstruct their nominal reference below.
 cfg=out/'bound.yaml';cfg.write_text(yaml.safe_dump(params));save(out/'frozen_outer_state.json',b)
 guard=None;motion=None;log=out/'motion.csv';code=1
 try:
  with (out/'guard_console.txt').open('w') as gf,(out/'motion_console.txt').open('w') as mf:
   guard=subprocess.Popen(['python3',str(ROOT/'scripts/cartesian_outer_passive_guard.py'),'--side','right','--output',str(out/'guard')],stdout=gf,stderr=subprocess.STDOUT,cwd=ROOT);time.sleep(1);assert guard.poll() is None
   motion=subprocess.Popen([str(BINARY),'--ros-args','--params-file',str(ROOT/'ros2/cartesian_outer_loop/defaults.yaml'),'--params-file',str(cfg),'-p',f'log:={log}'],stdout=mf,stderr=subprocess.STDOUT,cwd=ROOT)
   while motion.poll() is None:
    rows=read_rows(log)
    if rows:
     r=rows[-1];print('t=%.2fs J4目标=%.3f° 实际=%.3f°'%(float(r['elapsed_s']),np.degrees(float(r['q_ref4'])),np.degrees(float(r['q_actual4']))),flush=True)
    time.sleep(1)
   code=motion.returncode
 finally:
  for proc in [motion,guard]:
   if proc and proc.poll() is None:proc.send_signal(signal.SIGINT);proc.wait(timeout=5)
  rows=read_rows(log)
  if rows:
   last=rows[-1];command=np.array([float(last[f'q_ref{j}']) for j in range(1,8)]);pub=np.array([float(last[f'q_published{j}']) for j in range(1,8)]);new=dict(b,source=str(out),wire_q=(position_codes(pub)*25/65535-12.5).tolist(),nominal_q=(command-corr+.06*filt).tolist(),independent_final_hold_checked=False,deadband_mm=2.,owner='cartesian')
   (out/'prior_cartesian_state.json').write_bytes(STATE.read_bytes());save(STATE,new)
 if code!=0 or not rows or float(rows[-1]['elapsed_s'])<26.9:
  print((out/'motion_console.txt').read_text(),flush=True)
  raise RuntimeError('Motion incomplete; inspect console above; no automatic retry/return')
 hold=static(pid,out,'final_hold',3);cw,ca=latest(hold/'raw_can.jsonl');assert np.array_equal(position_codes(cw),position_codes(pub));new.update(wire_q=cw.tolist(),independent_final_hold_checked=True);save(STATE,new)
 after=snapshot('after');save(out/'after.json',{'directory':str(after)})
 subprocess.run(['python3',str(ROOT/'scripts/j4_position_pair_snapshot.py'),'--compare',str(before),str(after)],check=True,cwd=ROOT)
 print('J4_PAIR_TRIAL_PASS；新+1°参考继续保持，未自动返回。日志：'+str(out),flush=True)
if __name__=='__main__':main()
