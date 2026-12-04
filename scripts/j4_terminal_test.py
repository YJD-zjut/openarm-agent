#!/usr/bin/env python3
"""Operator-run J4 raise: existing driver, existing passive guard, one position trajectory.
--self-test is pure offline: no ROS, CAN, process signaling or motor commands.
"""
import argparse,csv,hashlib,json,math,os,re,signal,subprocess,sys,time
from pathlib import Path
import numpy as np
import yaml
ROOT=Path(__file__).resolve().parents[1]
MANIFEST=ROOT/'generated/stage3_encoder_observer_20261109/staging/manifest.json'
BINARY=ROOT/'generated/j4_terminal_test/bin/cartesian_outer_loop'
HOLD_BINARY=ROOT/'generated/j4_terminal_test/bin/cartesian_outer_loop_j4_hold'
WITHDRAW_BINARY=ROOT/'generated/j4_terminal_test/bin/cartesian_outer_loop_j4_withdraw'
BOTH_BINARY=ROOT/'generated/j4_terminal_test/bin/cartesian_outer_loop_j4_both'
HOLD_STATE=ROOT/'generated/j4_terminal_test/last_j4_hold_state.json'

def save(path,value):path.write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n')
def run(argv,log):
 with log.open('w') as f:
  p=subprocess.run([str(x) for x in argv],cwd=ROOT,stdout=f,stderr=subprocess.STDOUT)
 if p.returncode:
  print(log.read_text()[-6000:],flush=True)
  raise RuntimeError(f'Command failed ({p.returncode}); no automatic retry. Log: {log}')
 return log.read_text()
def driver():
 m=json.loads(MANIFEST.read_text());found=[]
 assert hashlib.sha256(Path(m['library']).read_bytes()).hexdigest()==m['library_sha256'],'Hardware library changed'
 for p in Path('/proc').glob('[0-9]*/maps'):
  try:
   if m['library'] in p.read_text():found.append(int(p.parent.name))
  except (OSError,PermissionError):pass
 assert len(found)==1,f'Expected one exact driver, got {found}; use terminal 2'
 return found[0]
def static(pid,out,label,duration=10):
 print(f'[{label}] {duration}秒独立保持检查（不发送CAN）...',flush=True)
 dest=out/label
 run([sys.executable,ROOT/'scripts/watch_encoder_static_candidate.py','--manifest',MANIFEST,'--pid',pid,'--duration',duration,'--output-dir',dest],out/f'{label}.txt')
 d=json.loads((dest/'outcome.json').read_text());assert d['static_watch_passed'],f'{label} failed: {d.get("fault")}'
 return dest

def latest(raw):
 from analyze_mit_tracking_offline import decode_command,decode_feedback
 commands={};actual={}
 for line in raw.open():
  x=json.loads(line);ident=x['id'];data=bytes.fromhex(x['data'])
  if 1<=ident<=7:commands[ident]=decode_command(data,[45,45,10,10,30,30,30][ident-1],[54,54,28,28,10,10,10][ident-1])
  elif 17<=ident<=23:
   j=ident-16;actual[j]=decode_feedback(data,[45,45,10,10,30,30,30][j-1],[54,54,28,28,10,10,10][j-1],j)
 assert len(commands)==len(actual)==7
 return np.array([commands[j]['q'] for j in range(1,8)]),np.array([actual[j]['q'] for j in range(1,8)])

def trajectory(q0):
 # One absolute 30-degree J4 target; all other references retained.
 target=q0.copy();target[3]=math.radians(30)
 assert -.001<q0[3]<math.radians(23),'J4 is not in the intended low start; no motion'
 t=np.linspace(0,38,1901);s=np.clip((t-2)/12,0,1);back=np.clip((t-20)/12,0,1)
 blend=lambda x:10*x**3-15*x**4+6*x**5
 progress=blend(s)-blend(back)
 q=q0[None,:]+progress[:,None]*(target-q0)[None,:]
 return t,q

def return_trajectory(q0,target):
 assert np.max(abs(np.delete(target-q0,3)))<1e-12,'Return would move other joint references'
 assert 0<=target[3]<q0[3]<=math.radians(31),'Expected a downward J4 return from the reviewed 30-degree reference'
 t=np.linspace(0,26,1301);s=np.clip((t-2)/12,0,1);blend=10*s**3-15*s**4+6*s**5
 return t,q0[None,:]+blend[:,None]*(target-q0)[None,:]

def nominal_bin_centres(wire):
 # Existing core.hpp convention: a centre value encodes to the SAME wire code.
 # In particular wire code32767 decodes to -0.000190738rad but has centre0.
 # This is not a motor zero reset or a change of the retained position code.
 q=np.minimum(wire+12.5/65535,12.5)
 q[np.abs(q)<1e-12]=0.
 before=np.rint((wire+12.5)*65535/25).astype(int)
 after=np.floor((q+12.5)*65535/25).astype(int)
 assert np.array_equal(before,after),'Bin-centre conversion changed wire codes'
 return q

def position_codes(values):
 from position_code_math import intended_position_code
 return np.array([intended_position_code(float(x)) for x in values])

def hold_resume(wire,pid,enabled):
 cartesian_state=ROOT/'generated/j4_terminal_test/last_cartesian_state.json'
 if cartesian_state.exists():
  s=json.loads(cartesian_state.read_text())
  if s['driver_pid']==pid and (not HOLD_STATE.exists() or cartesian_state.stat().st_mtime_ns>HOLD_STATE.stat().st_mtime_ns):
   raise AssertionError('Cartesian loop now owns the correction/filter state; use its runner or review a continuous handoff, do not clear it')
 if HOLD_STATE.exists():
  state=json.loads(HOLD_STATE.read_text())
  if state['driver_pid']==pid:
   assert np.max(abs(np.array(state['wire_q'])-wire))<1e-12,'J4 hold state and current wire differ; inspect retained correction before another trial'
   correction=float(state['correction_rad'])
   assert enabled or abs(correction)<1e-12,'J4 correction is retained; cannot switch OFF by clearing it. Resume ON or review a bumpless withdrawal.'
   if enabled:return np.array(state['nominal_q']),correction
 return nominal_bin_centres(wire),0.

def validate(t,q):
 import xml.etree.ElementTree as ET
 tree=ET.parse(ROOT/'generated/v10_bimanual_stock_gravity.urdf')
 for j in range(7):
  limit=tree.find(f"./joint[@name='openarm_right_joint{j+1}']/limit")
  assert q[:,j].min()>=float(limit.get('lower')) and q[:,j].max()<=float(limit.get('upper')),f'J{j+1} outside URDF limit; do not zero/reset reference'
 v=np.gradient(q,t,axis=0);acc=np.gradient(v,t,axis=0)
 assert np.max(abs(v))<.18 and np.max(abs(acc))<.1,'Offline reference dynamics failed'
 return {'max_nominal_velocity_rad_s':float(np.max(abs(v))),'max_nominal_acceleration_rad_s2':float(np.max(abs(acc)))}

def startup(out, gripper_feedback_bound=.030):
 pid=driver();print(f'核查现有硬件插件 PID={pid}；只启动右臂，左臂不激活。',flush=True)
 old=set((ROOT/'logs').glob('stage3_recovery_hold_*'))
 run([sys.executable,ROOT/'scripts/validate_stage3_baseline_rollback_startup.py','--deployment-manifest',MANIFEST,'--gripper-feedback-bound-rad',str(gripper_feedback_bound)],out/'activation.txt')
 new=set((ROOT/'logs').glob('stage3_recovery_hold_*'))-old;assert len(new)==1
 activation=new.pop();d=json.loads((activation/'result.json').read_text());assert d['hold_feedback_gate_passed'],'Startup hold failed; do not continue'
 for name in ['joint_state_broadcaster','right_forward_position_controller','right_gripper_controller']:
  run(['ros2','run','controller_manager','spawner',name],out/f'{name}.txt')
 hold=static(pid,out,'startup_hold');wire,actual=latest(hold/'raw_can.jsonl')
 print('STARTUP_PASS\n右臂实际角度(deg): '+str(np.round(np.degrees(actual),3).tolist()),flush=True)
 print('J4目标/实际(deg): %.3f / %.3f'%(math.degrees(wire[3]),math.degrees(actual[3])),flush=True)
 print('机械臂当前保持；接着执行 --test。启动日志: '+str(out),flush=True)
 save(out/'startup_summary.json',{'pid':pid,'startup_pass':True,'activation_log':str(activation),'wire_q':wire.tolist(),'actual_q':actual.tolist()})
 # Fresh driver has no Cartesian integral/filter history. Bind its verified
 # startup wire codes; never migrate an older driver's correction state.
 state_path=ROOT/'generated/j4_terminal_test/last_cartesian_state.json'
 if state_path.exists():
  (out/'prior_cartesian_state_ARCHIVE.json').write_bytes(state_path.read_bytes())
 initial_nominal=nominal_bin_centres(wire)
 state={'driver_pid':pid,'owner':'cartesian','wire_q':wire.tolist(),'nominal_q':initial_nominal.tolist(),'correction_q':[0.]*7,'filtered_velocity_q':[0.]*7,'source':str(out),'independent_final_hold_checked':True,'deadband_mm':2.,'fresh_driver_startup':True}
 save(state_path,state);save(out/'cartesian_startup_state.json',state)
 print('CARTESIAN_START_STATE_READY；新驱动初始参考已绑定，上次补偿状态已归档。',flush=True)


def read_rows(path):
 if not path.exists():return []
 # Read only complete lines while C++ still writes the file.
 text=path.read_text();lines=text[:text.rfind('\n')+1].splitlines()
 return [r for r in csv.DictReader(lines) if None not in r and all(v is not None for v in r.values())]

def summary(log,out,code,expected_end=26,final_hold_start=14,legs=None):
 rows=read_rows(log)
 if not rows:return {'completed':False,'exit_code':code,'reason':'No motion samples; inspect console'}
 t=np.array([float(r['elapsed_s']) for r in rows]);q=np.array([[float(r[f'q_actual{j}']) for j in range(1,8)] for r in rows]);ref=np.array([[float(r[f'q_ref{j}']) for j in range(1,8)] for r in rows]);v=np.array([[float(r[f'dq_actual{j}']) for j in range(1,8)] for r in rows]);initial=t<1.5;late=t>=max(14,t[-1]-2);q0=q[initial].mean(0);last=q[late].mean(0)
 p=np.array([[float(r[f'p{k}_actual']) for k in 'xyz'] for r in rows]);nom=np.array([[float(r[f'p{k}_ref']) for k in 'xyz'] for r in rows])
 report={'completed':bool(code==0 and t[-1]>=expected_end-.1),'exit_code':code,'recorded_s':float(t[-1]),'initial_actual_deg':np.degrees(q0).tolist(),'final_actual_deg':np.degrees(last).tolist(),'J4_nominal_target_deg':float(np.degrees(ref[-1,3])),'J4_actual_increment_deg':float(np.degrees(last[3]-q0[3])),'J4_final_nominal_error_deg':float(np.degrees((ref-q)[late,3].mean())),'J4_peak_nominal_tracking_error_deg':float(np.degrees(abs(ref[:,3]-q[:,3]).max())),'J4_peak_reported_speed_rad_s':float(abs(v[:,3]).max()),'final_hold_span_deg':np.degrees(np.ptp(q[t>=final_hold_start],axis=0)).tolist() if np.any(t>=final_hold_start) else None,'other_joints_max_change_deg':{f'J{j+1}':float(np.degrees(abs(q[:,j]-q0[j]).max())) for j in [0,1,2,4,5,6]},'encoder_FK_actual_increment_mm':((p[late].mean(0)-p[initial].mean(0))*1000).tolist(),'encoder_FK_final_error_mm':((nom-p)[late].mean(0)*1000).tolist(),'logs':str(out),'no_physical_TCP_precision_claim':True}
 report['legs']={}
 for name,start,hold_start,end in legs or []:
  mask=(t>=end-2)&(t<=end);motion=(t>=start)&(t<=end)
  if t[-1]<end-.1 or not np.any(mask):report['legs'][name]={'completed':False};continue
  settled=[i for i in np.flatnonzero((t>=hold_start)&(t<end)) if i+2<len(t) and t[i+2]<end and np.all(np.degrees(abs(ref[i:i+3,3]-q[i:i+3,3]))<=.3)]
  report['legs'][name]={'completed':True,'target_deg':float(np.degrees(ref[mask,3].mean())),'actual_deg':float(np.degrees(q[mask,3].mean())),'nominal_error_deg':float(np.degrees((ref-q)[mask,3].mean())),'peak_nominal_error_deg':float(np.degrees(abs(ref[motion,3]-q[motion,3]).max())),'hold_span_deg':float(np.degrees(np.ptp(q[(t>=hold_start)&(t<=end),3]))),'time_to_0p3deg_after_hold_s':float(t[settled[0]]-hold_start) if settled else None}
  last_sec=(t>=end-1)&(t<=end);last_ix=np.flatnonzero(t<=end)[-1]
  report['legs'][name].update(hold_end_instant_error_deg=float(np.degrees(ref[last_ix,3]-q[last_ix,3])),last_second_span_deg=float(np.degrees(np.ptp(q[last_sec,3]))),within_0p3deg_through_last_second=bool(np.all(np.degrees(abs(ref[last_sec,3]-q[last_sec,3]))<=.3)))
 if 'j4_hold_correction_rad' in rows[0]:
  corr=np.array([float(r['j4_hold_correction_rad']) for r in rows]);report.update(J4_final_correction_deg=float(np.degrees(corr[-1])),J4_peak_correction_deg=float(np.degrees(abs(corr).max())))
 if 'j4_withdraw_active' in rows[0]:
  withdrawing=np.array([float(r['j4_withdraw_active']) for r in rows]);indices=np.flatnonzero(withdrawing)
  groups=np.split(indices,np.where(np.diff(indices)>1)[0]+1) if len(indices) else []
  report['J4_withdrawal_windows_s']=[[float(t[g[0]]),float(t[g[-1]])] for g in groups]
  report['J4_withdrawal_window_s']=report['J4_withdrawal_windows_s'][0] if len(groups)==1 else None
  report['J4_withdrawal_planned_durations_s']=[float(rows[g[0]]['j4_withdraw_duration_s']) for g in groups]
  report['J4_withdrawal_duration_s']=max(float(r['j4_withdraw_duration_s']) for r in rows)
 raw=out/'guard/receiver/raw_can.jsonl'
 if raw.exists():
  command=None;errors=[];efforts=[];ff=[];last_wire=None
  begin=int(rows[0]['wall_ns']);end=int(rows[-1]['wall_ns'])
  for line in raw.open():
   x=json.loads(line)
   if x.get('joint')!=4:continue
   if x.get('kind')=='command':
    command=x['decoded'];last_wire=command['q']
    if begin<=x['kernel_realtime_ns']<=end:ff.append(command['ff'])
   elif x.get('kind')=='actual' and command and begin<=x['kernel_realtime_ns']<=end:
    errors.append(command['q']-x['decoded']['q']);efforts.append(x['decoded']['effort'])
  if errors:
   report.update(J4_peak_wire_feedback_error_deg=float(np.degrees(np.max(np.abs(errors)))),J4_last_wire_target_deg=math.degrees(last_wire),J4_effort_feedback_range_sdk=[min(efforts),max(efforts)],J4_wire_feedforward_range_sdk=[min(ff),max(ff)] if ff else None)
 report['final_nominal_joint_deg']=np.degrees(ref[-1]).tolist()
 save(out/'summary.json',report);return report

def test(out,return_from=None,hold_outer=False,withdraw=False,both=False,local_x5=False):
 pid=driver();binary=BOTH_BINARY if both else WITHDRAW_BINARY if withdraw else HOLD_BINARY if hold_outer else BINARY;seal=json.loads((ROOT/'generated/j4_terminal_test'/('both_binary_manifest.json' if both else 'withdraw_binary_manifest.json' if withdraw else 'hold_binary_manifest.json' if hold_outer else 'binary_manifest.json')).read_text());assert hashlib.sha256(binary.read_bytes()).hexdigest()==seal['sha256']
 controllers=run(['ros2','control','list_controllers'],out/'controllers.txt');plain=re.sub(r'\x1b\[[0-9;]*m','',controllers);names={line.split()[0]:line.split()[-1] for line in plain.splitlines() if len(line.split())>=3};assert names=={x:'active' for x in ['joint_state_broadcaster','right_forward_position_controller','right_gripper_controller']},'Unexpected controller state; no motion'
 hold=static(pid,out,'prehold',3);wire,actual=latest(hold/'raw_can.jsonl')
 assert max(abs(wire-actual))<.06,'Initial reference error'
 nominal0,hold_seed=hold_resume(wire,pid,hold_outer)
 if return_from:
  old=return_from.resolve();old_summary=json.loads((old/'summary.json').read_text());old_state=json.loads((old/'current_state.json').read_text());old_review=json.loads((old/'review.json').read_text())
  assert old_summary['completed'] and old_state['driver_pid']==pid and not old_summary.get('j4_hold_outer_enabled',False),'Source round incomplete, corrected, or driver restarted; no stale return'
  assert np.max(abs(wire-np.array(old_state['wire_q'])))<1e-12,'Current wire reference differs from source round; no stale return'
  target=nominal_bin_centres(np.array(old_review['initial_wire_q']))
  t,q=return_trajectory(nominal_bin_centres(wire),target)
  legs=[('return_to_start',2,14,26)];final_hold_start=14
 else:
  assert all(abs(x)<lim for x,lim in zip(actual,[.4,.4,.6,.4,1.5,.6,1.0])),'Not the reviewed hanging start'
  if local_x5:
   from local_x5_reference import design
   t,q=design(nominal0);legs=[('raise',2,14,20),('X_out',20,24,30),('X_back',30,34,40),('park',40,52,58)];final_hold_start=52
  else:
   t,q=trajectory(nominal0)
   legs=[('raise',2,14,20),('return_to_start',20,32,38)];final_hold_start=32
 review=validate(t,q)
 reference=out/'reference.csv'
 with reference.open('w') as f:
  w=csv.writer(f,lineterminator='\n');w.writerow(['time_s']+[f'q{j}' for j in range(1,8)]);w.writerows([[tt,*qq] for tt,qq in zip(t,q)])
 params=yaml.safe_load((ROOT/'results/J4_start_ff_20261113/candidate_BOUND.yaml').read_text());p=params['cartesian_position_outer_loop']['ros__parameters'];p.update(execute=False,j4_start_ff_enabled=False,reference_csv=str(reference),expected_initial_actual=actual.tolist(),expected_retained_reference=wire.tolist(),initial_correction_rad=[0.]*7,initial_filtered_velocity_rad_s=[0.]*7)
 p.update(j4_hold_outer_enabled=hold_outer,j4_hold_initial_correction_rad=hold_seed)
 if withdraw:p['j4_return_withdraw_enabled']=True
 if both:p['j4_initial_withdraw_start_s']=2.
 if hold_outer:p['j4_hold_windows_s']=[float(value) for _,_,hold_start,end in legs for value in [hold_start,end]]
 config=out/'bound.yaml';config.write_text(yaml.safe_dump(params,sort_keys=False));save(out/'review.json',dict(review,driver_pid=pid,initial_actual_q=actual.tolist(),initial_wire_q=wire.tolist(),initial_nominal_q=q[0].tolist(),j4_hold_outer_enabled=hold_outer,j4_return_withdraw_enabled=withdraw,j4_withdraw_both_directions=both,initial_hold_correction_rad=hold_seed,j4_target_deg=float(np.degrees(q[-1,3])),move_s=12,hold_s=6 if not return_from else 12,MIT_and_gravity_unchanged=True,return_from=str(return_from) if return_from else None,legs=legs,expected_end_s=float(t[-1]),automatic_return_on_normal_completion=True))
 guard=None;motion=None;code=1;report={};failure=None;log=out/'motion.csv'
 if local_x5:
  review_path=out/'review.json';review_data=json.loads(review_path.read_text());review_data.update(local_X5_task=True,cartesian_position_outer_enabled=False,nominal_move_seconds={'raise':12,'X_out':4,'X_back':4,'park':12});save(review_path,review_data)
 print('TEST_BEGIN：'+('抬至已测30°姿态 → X+5mm/返回 → 回低位；每处保持6秒，58秒参考；仅J4关节外环，无笛卡尔反馈外环。' if local_x5 else '从当前参考平滑返回此前起点：2秒保持 → 12秒返回 → 12秒保持。' if return_from else '2秒保持 → 12秒抬到30° → 6秒保持 → 12秒返回起始名义参考 → 6秒保持。')+f' J4保持外环={hold_outer}，平滑撤回={"both" if both else "return" if withdraw else "off"}，初始修正={math.degrees(hold_seed):.4f}°',flush=True)
 print('时间(s)  名义目标(°)  下发参考(°)  实际(°)  误差(°)  反馈速度(rad/s)',flush=True)
 try:
  with (out/'guard_console.txt').open('w') as gf,(out/'motion_console.txt').open('w') as mf:
   guard=subprocess.Popen([sys.executable,str(ROOT/'scripts/cartesian_outer_passive_guard.py'),'--side','right','--output',str(out/'guard')],cwd=ROOT,stdout=gf,stderr=subprocess.STDOUT)
   time.sleep(1)
   assert guard.poll() is None,'Passive guard failed to start'
   motion=subprocess.Popen([str(binary),'--ros-args','--params-file',str(ROOT/'ros2/cartesian_outer_loop/defaults.yaml'),'--params-file',str(config),'-p','execute:=true','-p',f'log:={log}'],cwd=ROOT,stdout=mf,stderr=subprocess.STDOUT)
   while motion.poll() is None:
    rows=read_rows(log)
    if rows:
     r=rows[-1];a=float(r['q_actual4']);b=float(r['q_ref4']);elapsed=float(r['elapsed_s']);phase=next((name for name,start,_,end in legs if start<=elapsed<=end),'initial_hold');print('%7.2f %12.3f %12.3f %10.3f %9.3f %14.4f  %s  修正=%+.3f°'%(elapsed,math.degrees(b),math.degrees(float(r['q_published4'])),math.degrees(a),math.degrees(b-a),float(r['dq_actual4']),phase,math.degrees(float(r.get('j4_hold_correction_rad',0)))),flush=True)
    time.sleep(1)
   code=motion.returncode
 except KeyboardInterrupt:
  print('收到Ctrl+C：停止推进参考，保留最后目标；这不等同于电机急停。',flush=True)
  failure='Operator interrupted this trial'
 except Exception as error:
  failure=str(error)
 finally:
  if motion and motion.poll() is None:
   motion.send_signal(signal.SIGINT)
   try:code=motion.wait(timeout=3)
   except subprocess.TimeoutExpired:motion.terminate();code=motion.wait(timeout=3)
  # Keep the independent monitor until the position publisher has ended.
  if guard and guard.poll() is None:
   guard.send_signal(signal.SIGINT)
   try:guard.wait(timeout=3)
   except subprocess.TimeoutExpired:guard.terminate();guard.wait(timeout=3)
  report=summary(log,out,code,float(t[-1]),final_hold_start,legs)
  report['j4_hold_outer_enabled']=hold_outer
  report['j4_return_withdraw_enabled']=withdraw
  report['j4_withdraw_both_directions']=both
  if local_x5:
   from local_x5_reference import metrics
   report['local_X5_task']=metrics(read_rows(log))
  last_rows=read_rows(log)
  if hold_outer and last_rows:
   r=last_rows[-1];published=np.array([float(r[f'q_published{j}']) for j in range(1,8)]);last_wire=position_codes(published)*25/65535-12.5
   save(HOLD_STATE,{'driver_pid':pid,'wire_q':last_wire.tolist(),'nominal_q':[float(r[f'q_ref{j}']) for j in range(1,8)],'correction_rad':float(r['j4_hold_correction_rad']),'source':str(out),'independent_final_hold_checked':False})
  print((out/'motion_console.txt').read_text()[-2500:] if (out/'motion_console.txt').exists() else '',flush=True)
  print('===== J4_RESULT_BEGIN =====\n'+json.dumps(report,indent=2,ensure_ascii=False)+'\n===== J4_RESULT_END =====',flush=True)
 # Always inspect retained state after a completed or stopped attempted motion.
 final=static(pid,out,'final_hold',3);cw,ca=latest(final/'raw_can.jsonl')
 # Compare final reference codes, not actual positions: holding residual may remain.
 expected=q[-1].copy()
 if hold_outer and last_rows:
  r=last_rows[-1];expected[3]+=float(r['j4_hold_correction_rad']);state=json.loads(HOLD_STATE.read_text());state.update(wire_q=cw.tolist(),independent_final_hold_checked=True);save(HOLD_STATE,state)
 expected_codes=position_codes(expected);actual_codes=position_codes(cw);restored=bool(report.get('completed') and np.array_equal(expected_codes,actual_codes))
 save(out/'current_state.json',{'wire_q':cw.tolist(),'actual_q':ca.tolist(),'driver_pid':pid,'automatic_return':True,'return_reference_reached':restored,'actual_return_residual_deg':np.degrees(ca-(np.array(old_review['initial_actual_q']) if return_from else actual)).tolist()})
 report.update(final_hold_passed=True,return_reference_reached=restored,final_wire_deg=np.degrees(cw).tolist(),actual_return_residual_deg=np.degrees(ca-(np.array(old_review['initial_actual_q']) if return_from else actual)).tolist());save(out/'summary.json',report)
 print(('RETURN_NOMINAL_GOAL_' if hold_outer else 'RETURN_REFERENCE_')+('PASS' if restored else 'NOT_REACHED')+'；实际回位残差(deg): '+str(np.round(report['actual_return_residual_deg'],4).tolist()),flush=True)
 print('FINAL_HOLD_PASS；最后线上J4目标=%.3f°，实际=%.3f°。原驱动继续保持，无需为正常归位重启。'%(math.degrees(cw[3]),math.degrees(ca[3])),flush=True)
 print('请粘贴 J4_RESULT_BEGIN 至 J4_RESULT_END、RETURN_REFERENCE、FINAL_HOLD 结果和任何报错。日志目录: '+str(out),flush=True)
 if failure or not report.get('completed') or not restored:raise RuntimeError(failure or 'This one trial did not complete its return; do not repeat automatically')

def main():
 ap=argparse.ArgumentParser(description=__doc__);g=ap.add_mutually_exclusive_group(required=True);g.add_argument('--startup',action='store_true');g.add_argument('--test',action='store_true');g.add_argument('--return-from',type=Path,help='One continuous return to the initial reference saved in this completed raise log');g.add_argument('--self-test',action='store_true');ap.add_argument('--j4-hold-loop',choices=['off','on'],default='off');ap.add_argument('--j4-return-transition',choices=['freeze','withdraw','both'],default='freeze');ap.add_argument('--local-x5',action='store_true');ap.add_argument('--gripper-feedback-bound-rad',type=float,choices=(.030,.035),default=.030);a=ap.parse_args();os.chdir(ROOT)
 if a.j4_hold_loop=='on' and not a.test:ap.error('--j4-hold-loop on applies only to --test')
 if a.j4_return_transition!='freeze' and (not a.test or a.j4_hold_loop!='on'):ap.error('withdraw/both requires --test --j4-hold-loop on')
 if a.local_x5 and (not a.test or a.j4_hold_loop!='on' or a.j4_return_transition!='both'):ap.error('--local-x5 requires --test --j4-hold-loop on --j4-return-transition both')
 if a.self_test:
  t,q=trajectory(np.array([.01,.02,0.,.01,0.,0.,0.]));d=validate(t,q);assert np.allclose(q[0],[.01,.02,0,.01,0,0,0]) and np.array_equal(q[-1],q[0]) and abs(q[t==20,3][0]-math.radians(30))<1e-12;assert np.max(np.abs(np.delete(q-q[0],3,axis=1)))==0;assert np.all(np.diff(q[t<=20,3])>=-1e-14) and np.all(np.diff(q[t>=20,3])<=1e-14)
  rt,rq=return_trajectory(q[t==20][0],q[0]);validate(rt,rq);assert np.allclose(rq[-1],q[0]) and np.all(np.diff(rq[:,3])<=1e-14)
  for start in [-.1,.5]:
   try:trajectory(np.array([0.,0.,0.,start,0.,0.,0.]))
   except AssertionError:continue
   raise RuntimeError('Invalid start accepted')
  codes=np.array([32768,32768,32768,32767,32768,32768,32768]);wire=codes*25/65535-12.5;centres=nominal_bin_centres(wire);assert centres[3]==0.;tt,qq=trajectory(centres);validate(tt,qq)
  print('OFFLINE_PASS: endpoint, continuity, monotonicity, joint limits, velocity/acceleration, invalid starts, unchanged zero-bin wire code; no ROS/CAN opened. '+json.dumps(d));return
 out=ROOT/'logs'/('j4_terminal_'+('startup_' if a.startup else 'return_' if a.return_from else 'raise_return_')+time.strftime('%Y%m%d_%H%M%S'));out.mkdir(exist_ok=False);print('LOG_DIR='+str(out),flush=True)
 try:
  if a.startup:startup(out,a.gripper_feedback_bound_rad)
  else:test(out,a.return_from,a.j4_hold_loop=='on',a.j4_return_transition!='freeze',a.j4_return_transition=='both',a.local_x5)
 except Exception as e:
  save(out/'error.json',{'error':str(e),'no_automatic_retry':True});print('STOP: '+str(e)+'\n日志: '+str(out),flush=True);raise SystemExit(1)
if __name__=='__main__':main()
