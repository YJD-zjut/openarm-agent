"""Bind a reviewed short-Y proposal to fresh active feedback; offline only."""
import argparse,hashlib,json,sys,time
from pathlib import Path
import numpy as np,PyKDL as kdl
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'src')]
from controllers.serial_chain_kinematics import SerialChainKinematics
from calibration.homing_hardware import make_gravity_chain
from analyze_mit_tracking_offline import decode_feedback,decode_command
from position_code_math import intended_position_code
from prepare_mit_a_reentry import design

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--capture',type=Path,required=True);ap.add_argument('--output-dir',type=Path,required=True);ap.add_argument('--stage',choices=['entry','Y'],required=True);ap.add_argument('--measurement-review',type=Path);a=ap.parse_args()
 assert time.time()-a.capture.stat().st_mtime<120,'New capture required'
 rows=[json.loads(l) for l in a.capture.open()];assert rows
 actual=[];ref=[]
 for j in range(1,9):
  limits=(45,54) if j<=2 else (10,28) if j<=4 else (30,10)
  fb=[decode_feedback(bytes.fromhex(r['data']),*limits,j) for r in rows if r['id']==16+j and len(bytes.fromhex(r['data']))==8]
  cmds=[decode_command(bytes.fromhex(r['data']),*limits) for r in rows if r['id']==j]
  assert {r['state'] for r in fb}=={1}
  assert len(fb)>100 and len(cmds)>100 and np.ptp([r['q'] for r in fb])<.003 and np.ptp([r['q'] for r in cmds])==0
  if j<=7:
   assert {r['kp_code'] for r in cmds}=={[540,540,495,475,108,163,108][j-1]}
   assert {r['kd_code'] for r in cmds}=={[2293,2129,1638,1474,655,573,491][j-1]}
   assert {r['v_code'] for r in cmds}=={2047}
   actual.append(fb[-1]['q']);ref.append(cmds[-1]['q'])
 assert max(abs(np.array(actual)-ref))<.06
 source=ROOT/'results/mit_diagnosis_20261109/short_Y_encoder_proposal/proposal.json';proposal=json.loads(source.read_text())
 model=ROOT/'generated/v10_bimanual_stock_gravity.urdf';kin=SerialChainKinematics.from_urdf_file(model,'right')
 manifest=ROOT/'generated/stage3_encoder_observer_20261109/staging/manifest.json'
 m=json.loads(manifest.read_text());assert sha(m['library'])==m['library_sha256']
 if a.stage=='entry':
  p=json.loads((ROOT/'results/mit_diagnosis_20261109/A_H5_round/entry_plan.json').read_text())
  p.update(design(kin,ref,actual,proposal['Y_samples'][0]['q'],56,12))
  p['executor_script']='scripts/run_v4_A_entry_20261109.py'
  p['model_height_floor_m']=float(kin.forward(actual)[2,3]-.005)
  samples=p['samples']
 else:
  assert a.measurement_review,'Require new camera visibility/noise review after entry'
  camera=json.loads(a.measurement_review.read_text());assert camera['passed'] and camera['serial']=='035622061159'
  assert time.time()-a.measurement_review.stat().st_mtime<120
  assert max(abs(np.array(ref)-proposal['Y_samples'][0]['q']))<.0004
  p=json.loads((ROOT/'results/mit_diagnosis_20261109/A_H5_round/execution_plan_camera_bound.json').read_text())
  samples=proposal['Y_samples']
  trajectory=dict(name='short_Y_encoder_diagnostic',duration_sec=104.,period_sec=.02,samples=samples)
  a.output_dir.mkdir(exist_ok=False)
  trajectory_file=a.output_dir/'trajectory.json';trajectory_file.write_text(json.dumps(trajectory,indent=2))
  p.update(trajectory_name='short_Y_encoder',duration_sec=104.,trajectory_a_source=str(trajectory_file.resolve()),trajectory_a_sha256=sha(trajectory_file),executor_script='scripts/run_short_Y_encoder_once.py',start_reference_rad=ref,start_actual_rad=actual,initial_reference_error_rad=(np.array(ref)-actual).tolist(),start_codes=[intended_position_code(v) for v in ref],paired_hold_codes=proposal['paired_codes'],trial_id=a.output_dir.name,trial_role='paired_encoder_diagnostic')
  p['conditions'].update(duration_sec=104.,trajectory_sha256=p['trajectory_a_sha256'],phase_schema=list(dict.fromkeys(r['phase'] for r in samples)))
  p['additional_artifacts_sha256'][str(a.measurement_review.resolve())]=sha(a.measurement_review)
 q=np.array([r['q'] for r in samples]);offset=np.array(actual)-ref
 assert all(kin.within_limits(x) and kin.within_limits(x+offset) for x in q)
 chain=make_gravity_chain(model);solver=kdl.ChainDynParam(chain,kdl.Vector(0,0,-9.81));peak=np.zeros(7)
 for x in q:
  for pose in (x,x+offset):
   qa,tau=kdl.JntArray(7),kdl.JntArray(7)
   for j in range(7):qa[j]=float(pose[j])
   assert solver.JntToGravity(qa,tau)>=0
   peak=np.maximum(peak,np.abs([tau[j]*.75 for j in range(7)]))
 assert np.all(peak<=[6,6,3.5,3.5,2,1.5,1.5])
 p.update(deployment_manifest=str(manifest),capture_source=str(a.capture.resolve()),capture_sha256=sha(a.capture),reference_lower_rad=q.min(axis=0).tolist(),reference_upper_rad=q.max(axis=0).tolist(),gravity_peak_requested_sdk=peak.tolist(),gravity_no_clipping_model=True,initial_condition_policy='captured_retained_error_no_reset',executor_sha256=sha(ROOT/p['executor_script']))
 for f in p['additional_artifacts_sha256']:p['additional_artifacts_sha256'][f]=sha(ROOT/f)
 for f in ['scripts/short_Y_phase_services.py','scripts/encoder_static_handshake_v2.py','scripts/encoder_read_handshake.py','scripts/watch_encoder_static_candidate.py']:
  p['additional_artifacts_sha256'][f]=sha(ROOT/f)
 a.output_dir.mkdir(exist_ok=True);out=a.output_dir/'plan.json'
 with out.open('x') as stream:json.dump(p,stream,indent=2)
 print(json.dumps({'plan':str(out),'sha256':sha(out),'execution_allowed':False}))
if __name__=='__main__':main()
