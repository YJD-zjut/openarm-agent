"""Offline geometry/timing proposal. No hardware entry point."""
import sys,json,hashlib
from pathlib import Path
import numpy as np
import PyKDL as kdl
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'src')]
from prepare_mit_a_reentry import design
from controllers.serial_chain_kinematics import SerialChainKinematics
from calibration.homing_hardware import make_gravity_chain
from analyze_mit_tracking_offline import decode_feedback,decode_command
from position_code_math import intended_position_code
folder=ROOT/'results/mit_diagnosis_20261109/short_Y_encoder_proposal';folder.mkdir(exist_ok=False)
cap=ROOT/'results/mit_diagnosis_20261109/encoder_readiness_review/short_Y_entry_capture.jsonl'
rows=[json.loads(x) for x in cap.open()];actual=[];ref=[]
for j in range(1,9):
 limits=(45,54) if j<=2 else (10,28) if j<=4 else (30,10)
 fb=[decode_feedback(bytes.fromhex(r['data']),*limits,j) for r in rows if r['id']==16+j]
 cmd=[decode_command(bytes.fromhex(r['data']),*limits) for r in rows if r['id']==j]
 assert fb and cmd and {x['state'] for x in fb}=={1}
 assert np.ptp([x['q'] for x in fb])<.003 and np.ptp([x['q'] for x in cmd])==0
 if j<=7:
  assert {x['kp_code'] for x in cmd}=={[540,540,495,475,108,163,108][j-1]}
  assert {x['kd_code'] for x in cmd}=={[2293,2129,1638,1474,655,573,491][j-1]} and {x['v_code'] for x in cmd}=={2047}
  actual.append(fb[-1]['q']);ref.append(cmd[-1]['q'])
assert max(abs(np.array(actual)-ref))<.06
model=ROOT/'generated/v10_bimanual_stock_gravity.urdf';kin=SerialChainKinematics.from_urdf_file(model,'right')
source=ROOT/'results/mit_diagnosis_20261109/A_H5_offline_design.json';old=json.loads(source.read_text())
y=[r for r in old['samples'] if r['t']>=52];start=y[0]['q']
entry=design(kin,ref,actual,start,56,12)
samples=[dict(t=round(k*.02,8),phase='initial_hold',q=start) for k in range(600)]
t=12.
for phase in dict.fromkeys(r['phase'] for r in y):
 group=[r for r in y if r['phase']==phase]
 if phase=='y0_final_hold':group=group[:-1]
 for r in group:samples.append(dict(t=round(t,8),phase=phase,q=r['q']));t+=.02
 if phase in ('y5_forward_hold','y5_return_hold'):
  for _ in range(600):samples.append(dict(t=round(t,8),phase=phase,q=group[-1]['q']));t+=.02
samples.append(dict(t=round(t,8),phase='y0_final_hold',q=start))
q=np.array([r['q'] for r in samples]);v=np.gradient(q,.02,axis=0);acc=np.gradient(v,.02,axis=0)
assert round(t,6)==104 and all(kin.within_limits(p,.02) for p in q)
assert abs(v).max()<=old['original_reference_caps']['velocity']+1e-5 and abs(acc).max()<=old['original_reference_caps']['acceleration']+1e-4
chain=make_gravity_chain(model);solver=kdl.ChainDynParam(chain,kdl.Vector(0,0,-9.81))
def gravity(poses):
 peak=np.zeros(7)
 for p in poses:
  qa,tau=kdl.JntArray(7),kdl.JntArray(7)
  for j in range(7):qa[j]=float(p[j])
  assert solver.JntToGravity(qa,tau)>=0
  peak=np.maximum(peak,np.abs([tau[j]*.75 for j in range(7)]))
 assert np.all(peak<=[6,6,3.5,3.5,2,1.5,1.5]);return peak.tolist()
offset=np.array(actual)-ref
entry['gravity_peak_sdk']=gravity([np.array(r['q'])+d for r in entry['samples'] for d in (np.zeros(7),offset)])
paired={ph:[intended_position_code(float(x)) for x in next(r['q'] for r in samples if r['phase']==ph)] for ph in ('y5_forward_hold','y5_return_hold')}
assert paired['y5_forward_hold']==paired['y5_return_hold']
proposal=dict(offline_only=True,execution_allowed=False,executor_prepared=False,entry=entry,Y_samples=samples,Y_duration_sec=104,paired_hold_sec=24,paired_codes=paired,nominal_Y_amplitude_mm=20,peak_reference_velocity_rad_s=abs(v).max(axis=0).tolist(),peak_reference_acceleration_rad_s2=abs(acc).max(axis=0).tolist(),Y_reference_gravity_peak_sdk=gravity(q),capture_source=str(cap),capture_sha256=hashlib.sha256(cap.read_bytes()).hexdigest(),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),requires_post_entry_actual_envelope_review=True,parameter_reads=28,reads_only_during_static_holds=True,no_gain_change=True,maximum_cycles=1,automatic_retry=False)
(folder/'proposal.json').write_text(json.dumps(proposal,indent=2)+'\n')
print(json.dumps({k:val for k,val in proposal.items() if k not in ('entry','Y_samples')},indent=2))
