#!/usr/bin/env python3
"""One operator-run X5 trial using existing Cartesian feedback with ONE correction vector."""
import argparse,csv,json,hashlib,time,signal,subprocess,re,tempfile
from pathlib import Path
import numpy as np,yaml
from j4_terminal_test import ROOT,driver,static,latest,validate,read_rows,position_codes,save,run
from local_x5_reference import design,metrics,anchored_design,SerialChainKinematics
J4_STATE=ROOT/'generated/j4_terminal_test/last_j4_hold_state.json'
STATE=ROOT/'generated/j4_terminal_test/last_cartesian_state.json'
BINARY=ROOT/'generated/j4_terminal_test/bin/cartesian_outer_loop_shared'
CLOCK_BINARY=ROOT/'generated/shared_clock_candidate/cartesian_outer_loop'
CLOCK_MANIFEST=ROOT/'generated/shared_clock_candidate/manifest.json'

def resume(wire,pid,paths):
 candidates=[]
 for path in paths:
  if path.exists():
   state=json.loads(path.read_text())
   if state['driver_pid']==pid:candidates.append((path.stat().st_mtime_ns,path,state))
 assert candidates,'No same-driver correction state available; inspect current control state'
 _,path,s=max(candidates,key=lambda x:x[0]);assert np.max(abs(np.array(s['wire_q'])-wire))<1e-12,'Latest saved reference does not match live wire; do not reset correction'
 nominal=np.array(s['nominal_q']);corr=np.array(s['correction_q']) if 'correction_q' in s else np.array([0.,0.,0.,s['correction_rad'],0.,0.,0.]);filt=np.array(s.get('filtered_velocity_q',[0.]*7));assert max(abs(corr))<=.08
 raw=nominal+corr-.06*filt;assert np.array_equal(position_codes(raw),position_codes(wire)),'Seeded command does not reproduce wire codes'
 return nominal,corr,filt,str(path)

def retain(out,pid,rows,wire=None,checked=False,deadband_mm=1.):
 if not rows:return
 r=rows[-1];pub=np.array([float(r[f'q_published{j}']) for j in range(1,8)]);state={'driver_pid':pid,'owner':'cartesian','wire_q':(position_codes(pub)*25/65535-12.5).tolist() if wire is None else wire.tolist(),'nominal_q':[float(r[f'q_ref{j}']) for j in range(1,8)],'correction_q':[float(r[f'correction{j}']) for j in range(1,8)],'filtered_velocity_q':[float(r[f'dq_filtered{j}']) for j in range(1,8)],'source':str(out),'independent_final_hold_checked':checked,'deadband_mm':deadband_mm};save(STATE,state);save(out/'current_state.json',state)

def capture_anchor(raw):
 model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');current={};samples=[]
 for line in raw.open():
  row=json.loads(line);ident=row['id'];data=bytes.fromhex(row['data'])
  if 17<=ident<=23 and len(data)==8 and data[0]>>4==1 and data[0]&15==ident-16:
   current[ident-16]=(row['t'],int.from_bytes(data[1:3],'big')*25/65535-12.5)
   if ident==20 and len(current)==7 and max(row['t']-x[0] for x in current.values())<.1:samples.append((row['t'],np.array([current[j][1] for j in range(1,8)])))
 assert samples,'No full seven-joint anchor samples'
 selected=[x for x in samples if x[0]>=samples[-1][0]-1.];assert selected[-1][0]-selected[0][0]>.8
 positions=np.array([model.forward(x[1])[:3,3] for x in selected]);return {'XYZ_m':positions.mean(0).tolist(),'q_rad':np.mean([x[1] for x in selected],axis=0).tolist(),'FK_span_mm':(np.ptp(positions,axis=0)*1000).tolist(),'samples':len(selected),'time_window_monotonic_s':[selected[0][0],selected[-1][0]]}

def execute(out,deadband_mm=None,stage='full',context=None,shared_clock=False):
 binary=CLOCK_BINARY if shared_clock else BINARY
 pid=driver();seal=json.loads((ROOT/'generated/j4_terminal_test/shared_binary_manifest.json').read_text());assert hashlib.sha256(BINARY.read_bytes()).hexdigest()==seal['sha256']
 if shared_clock:
  assert stage=='anchored' and deadband_mm==2.,'Shared clock candidate is only reviewed for actual-anchor X5 with 2mm deadband'
  candidate=json.loads(CLOCK_MANIFEST.read_text());assert hashlib.sha256(binary.read_bytes()).hexdigest()==candidate['sha256']
 text=run(['ros2','control','list_controllers'],out/'controllers.txt');plain=re.sub(r'\x1b\[[0-9;]*m','',text);states={s.split()[0]:s.split()[-1] for s in plain.splitlines() if len(s.split())>=3};assert states=={s:'active' for s in ['joint_state_broadcaster','right_forward_position_controller','right_gripper_controller']},'Unexpected controllers'
 hold=Path(context['final_hold_dir']) if stage=='anchored' else static(pid,out,'prehold',3)
 wire,actual=latest(hold/'raw_can.jsonl');nominal,corr,filt,source=resume(wire,pid,[J4_STATE,STATE]);assert max(abs(wire-actual))<.06
 if deadband_mm is None:deadband_mm=float(json.loads(Path(source).read_text()).get('deadband_mm',1.))
 assert deadband_mm in (1.,2.),'Review the requested deadband; no automatic parameter search'
 anchor=None
 if stage=='anchored':
  assert pid==context['driver_pid'],'Driver changed between stages'
  anchor=capture_anchor(hold/'raw_can.jsonl');t,q=anchored_design(nominal,anchor['XYZ_m'],np.array(context['original_low_nominal_q']));save(out/'actual_anchor.json',anchor)
 else:
  assert all(abs(x)<lim for x,lim in zip(actual,[.4,.4,.6,.4,1.5,.6,1.0])),'Expected low start'
  t,q=design(nominal)
  if stage=='raise':keep=t<=20;t,q=t[keep],q[keep]
 review=validate(t,q);reference=out/'reference.csv'
 with reference.open('w') as f:
  w=csv.writer(f,lineterminator='\n');w.writerow(['time_s']+[f'q{j}' for j in range(1,8)]);w.writerows(zip(t,*q.T))
 base=yaml.safe_load((ROOT/'results/J4_start_ff_20261113/candidate_BOUND.yaml').read_text());p=base['cartesian_position_outer_loop']['ros__parameters'];p.update(mode='closed',execute=False,deadband_mm=deadband_mm,j4_start_ff_enabled=False,j4_hold_outer_enabled=False,j4_hold_initial_correction_rad=0.,j4_return_withdraw_enabled=False,j4_initial_withdraw_start_s=-1.,seed_first_command=True,reference_csv=str(reference),expected_initial_actual=actual.tolist(),expected_retained_reference=wire.tolist(),initial_correction_rad=corr.tolist(),initial_filtered_velocity_rad_s=filt.tolist());p.update(shared_clock_enabled=shared_clock);
 if shared_clock:p['shared_clock_segments']=[2.,6.,1.,12.,16.,1.,22.,34.,0.]
 config=out/'bound.yaml';config.write_text(yaml.safe_dump(base,sort_keys=False));save(out/'review.json',dict(review,driver_pid=pid,source_state=source,initial_nominal=nominal.tolist(),initial_correction=corr.tolist(),initial_filter=filt.tolist(),initial_actual=actual.tolist(),initial_wire=wire.tolist(),correction_owner='Cartesian only; J4 joint loop OFF',deadband_mm=deadband_mm,duration_s=float(t[-1]),stage=stage,actual_anchor=anchor,MIT_and_gravity_unchanged=True,shared_clock_enabled=shared_clock))
 print(f'CARTESIAN_TEST_BEGIN：阶段={stage}，共享时钟={shared_clock}，死区={deadband_mm}mm，参考时长={t[-1]:.0f}s；首指令保持原位置码。',flush=True)
 if anchor:print('实际目标锚点(m): '+str(anchor['XYZ_m']),flush=True)
 guard=None;motion=None;code=1;fault=None;log=out/'motion.csv'
 try:
  with (out/'guard_console.txt').open('w') as gf,(out/'motion_console.txt').open('w') as mf:
   guard=subprocess.Popen(['python3',str(ROOT/'scripts/cartesian_outer_passive_guard.py'),'--side','right','--output',str(out/'guard')],cwd=ROOT,stdout=gf,stderr=subprocess.STDOUT);time.sleep(1);assert guard.poll() is None,'Guard startup failed'
   motion=subprocess.Popen([str(binary),'--ros-args','--params-file',str(ROOT/'ros2/cartesian_outer_loop/defaults.yaml'),'--params-file',str(config),'-p','execute:=true','-p',f'log:={log}'],cwd=ROOT,stdout=mf,stderr=subprocess.STDOUT)
   while motion.poll() is None:
    rows=read_rows(log)
    if rows:
     r=rows[-1];error=np.array([float(r[k]) for k in ['ex','ey','ez']])*1000;print('t=%6.2fs TCP误差(mm)=%s norm=%.3f'%(float(r['elapsed_s']),np.round(error,3).tolist(),np.linalg.norm(error)),flush=True)
    time.sleep(1)
   code=motion.returncode
 except KeyboardInterrupt:fault='Operator interrupted; last command retained, no forced return'
 except Exception as e:fault=str(e)
 finally:
  if motion and motion.poll() is None:
   motion.send_signal(signal.SIGINT)
   try:code=motion.wait(timeout=3)
   except subprocess.TimeoutExpired:motion.terminate();code=motion.wait(timeout=3)
  if guard and guard.poll() is None:
   guard.send_signal(signal.SIGINT)
   try:guard.wait(timeout=3)
   except subprocess.TimeoutExpired:guard.terminate();guard.wait(timeout=3)
  rows=read_rows(log);retain(out,pid,rows,deadband_mm=deadband_mm)
  def real_time(virtual):
   return float(np.interp(virtual,[float(r['reference_time_s']) for r in rows],[float(r['elapsed_s']) for r in rows])) if shared_clock and rows else virtual
  task=metrics(rows,actual_anchor=anchor['XYZ_m'],anchor_q=anchor['q_rad'],base_window=(real_time(1),real_time(2)),task_window=(real_time(2),real_time(22)),legs=[('X_out',real_time(2),real_time(12),np.array([.005,0,0])),('X_back',real_time(12),real_time(22),np.zeros(3))]) if stage=='anchored' else metrics(rows) if stage=='full' else {'not_started':True}
  if shared_clock and rows and float(rows[-1]['reference_time_s'])<22-.1:task={'completed':False,'reason':'Shared reference did not complete local task; inspect raw CSV'}
  result={'completed':bool(code==0 and rows and float(rows[-1]['reference_time_s'] if shared_clock else rows[-1]['elapsed_s'])>=t[-1]-.1),'exit_code':code,'fault':fault,'local_X5_task':task,'actual_anchor_used_for_goals':stage=='anchored','joint_outer_enabled':False,'correction_owner':'single Cartesian vector','deadband_mm':deadband_mm,'logs':str(out),'shared_clock_enabled':shared_clock,'real_duration_s':float(rows[-1]['elapsed_s']) if rows else 0.}
  if anchor:result['planned_absolute_goals_XYZ_m']={'X_out':(np.array(anchor['XYZ_m'])+[.005,0,0]).tolist(),'X_back':anchor['XYZ_m']}
  if rows:
   result.update(final_correction_deg=np.degrees([float(rows[-1][f'correction{j}']) for j in range(1,8)]).tolist(),final_actual_deg=np.degrees([float(rows[-1][f'q_actual{j}']) for j in range(1,8)]).tolist(),final_nominal_deg=np.degrees([float(rows[-1][f'q_ref{j}']) for j in range(1,8)]).tolist(),first_TCP_error_mm=[float(rows[0][key])*1000 for key in ['ex','ey','ez']],final_TCP_error_mm=[float(rows[-1][key])*1000 for key in ['ex','ey','ez']])
  save(out/'summary.json',result);print((out/'motion_console.txt').read_text()[-2000:] if (out/'motion_console.txt').exists() else '',flush=True)
  if stage!='raise':print('===== CARTESIAN_RESULT_BEGIN =====\n'+json.dumps(result,indent=2,ensure_ascii=False)+'\n===== CARTESIAN_RESULT_END =====',flush=True)
 final=static(pid,out,'final_hold',3);cw,ca=latest(final/'raw_can.jsonl');retain(out,pid,rows,cw,True,deadband_mm);result['final_hold_passed']=True;save(out/'summary.json',result)
 print('FINAL_HOLD_PASS；七关节实际(deg): '+str(np.round(np.degrees(ca),4).tolist()),flush=True)
 print('修正和滤波状态已保留。'+('下一步采集实际锚点并生成X目标。' if stage=='raise' else '名义轨迹已回低位，请粘贴结果JSON和FINAL_HOLD。'),flush=True)
 if fault or not result['completed']:raise RuntimeError(fault or 'Trial stopped; no automatic retry')
 return dict(result,original_low_nominal_q=nominal.tolist(),driver_pid=pid,final_hold_dir=str(final))

def execute_actual_anchor(out,deadband_mm,shared_clock=False):
 first=out/'raise';first.mkdir();context=execute(first,deadband_mm,stage='raise')
 second=out/'local';second.mkdir();return execute(second,context['deadband_mm'],stage='anchored',context=context,shared_clock=shared_clock)

def main():
 ap=argparse.ArgumentParser();g=ap.add_mutually_exclusive_group(required=True);g.add_argument('--test',action='store_true');g.add_argument('--self-test',action='store_true');ap.add_argument('--deadband-mm',type=float,choices=[1.,2.],help='Explicit single candidate; omitted inherits saved value, historically 1mm');ap.add_argument('--actual-anchor',action='store_true');ap.add_argument('--shared-clock',action='store_true',help='One reviewed X5 candidate; requires --actual-anchor --deadband-mm 2');a=ap.parse_args()
 if a.shared_clock:assert a.actual_anchor and a.deadband_mm==2.,'Candidate requires actual-anchor X5 and unchanged 2mm deadband'
 if a.self_test:
  s=json.loads(J4_STATE.read_text());wire=np.array(s['wire_q']);n,c,f,_=resume(wire,s['driver_pid'],[J4_STATE]);assert c[3]==s['correction_rad'] and np.count_nonzero(c)==1 and not np.any(f);t,q=design(n);validate(t,q)
  with tempfile.TemporaryDirectory() as temp:
   path=Path(temp)/'state.json';saved=dict(driver_pid=1,wire_q=wire.tolist(),nominal_q=n.tolist(),correction_q=c.tolist(),filtered_velocity_q=f.tolist());save(path,saved);nn,cc,ff,_=resume(wire,1,[path]);assert np.array_equal(cc,c)
   try:resume(wire+.001,1,[path])
   except AssertionError:pass
   else:raise RuntimeError('Mismatch accepted')
  print('PASS offline: J4 correction migration, same output codes, Cartesian resume, mismatched wire rejection, unchanged X5 path; no ROS/CAN');return
 out=ROOT/'logs'/('cartesian_X5_shared_'+time.strftime('%Y%m%d_%H%M%S'));out.mkdir(exist_ok=False);print('LOG_DIR='+str(out),flush=True)
 try:
  if a.actual_anchor:
   execute_actual_anchor(out,a.deadband_mm,a.shared_clock)
  else:execute(out,a.deadband_mm)
 except Exception as e:save(out/'error.json',{'error':str(e)});print('STOP: '+str(e)+'\n日志: '+str(out),flush=True);raise SystemExit(1)
if __name__=='__main__':main()
