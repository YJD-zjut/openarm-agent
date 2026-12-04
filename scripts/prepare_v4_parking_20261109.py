import sys,json,hashlib
from pathlib import Path
import numpy as np
import PyKDL as kdl
root=Path('/home/yjd/openarm_skill_graph_demo');sys.path[:0]=[str(root/'scripts'),str(root/'src')]
from prepare_mit_a_reentry import design
from controllers.serial_chain_kinematics import SerialChainKinematics
from calibration.homing_hardware import make_gravity_chain
from analyze_mit_tracking_offline import decode_feedback,decode_command
cap=root/'results/mit_daily_20261109/v4_parking_capture.jsonl';rows=[json.loads(l) for l in cap.open()];q=[];ref=[]
for j in range(1,8):
 rr=(45,54) if j<=2 else (10,28) if j<=4 else (30,10)
 a=[decode_feedback(bytes.fromhex(r['data']),*rr,j) for r in rows if r['id']==j+16 and len(bytes.fromhex(r['data']))==8]
 c=[decode_command(bytes.fromhex(r['data']),*rr) for r in rows if r['id']==j and len(bytes.fromhex(r['data']))==8]
 assert a and c and {v['state'] for v in a}=={1}
 assert np.ptp([v['q'] for v in a])<.003 and np.ptp([v['q'] for v in c])==0
 assert {v['kp_code'] for v in c}=={[540,540,495,475,108,163,108][j-1]}
 q.append(a[-1]['q']);ref.append(c[-1]['q'])
assert np.max(np.abs(np.array(q)-ref))<.06
old=json.load(open(root/'results/mit_round1_20261105/j3_round_entry_plan_20261106.json'));a=json.load(open(root/old['trajectory_a_source']))
kin=SerialChainKinematics.from_urdf_file(root/'generated/v10_bimanual_stock_gravity.urdf','right');new=design(kin,ref,q,json.load(open(root/'results/mit_daily_20261109/entry_plan.json'))['start_reference_rad'],56,12)
p={**old,**new};p['executor_script']='scripts/run_v4_parking_20261109.py';p['trajectory_purpose']='reviewed_clear_air_parking_for_v4_handoff';p['initial_condition_policy']='captured_retained_error_no_reset';p['deployment_manifest']=str(root/'generated/stage3_j2_j3_gain_interface_20261109/staging/manifest.json');p['capture_source']=str(cap);p['capture_sha256']=hashlib.sha256(cap.read_bytes()).hexdigest();p['model_height_floor_m']=float(min(kin.forward(np.array(row['q'])+offset)[2,3] for row in new['samples'] for offset in (np.zeros(7),np.array(q)-ref))-.005)
chain=make_gravity_chain(root/'generated/v10_bimanual_stock_gravity.urdf');solver=kdl.ChainDynParam(chain,kdl.Vector(0,0,-9.81));peak=np.zeros(7)
for sample in new['samples'][::5]:
 for pose in [np.array(sample['q']),np.array(sample['q'])+np.array(q)-ref]:
  qa,tau=kdl.JntArray(7),kdl.JntArray(7)
  for j in range(7):qa[j]=float(pose[j])
  assert solver.JntToGravity(qa,tau)>=0;peak=np.maximum(peak,np.abs([tau[j]*.75 for j in range(7)]))
assert np.all(peak<=[6,6,3.5,3.5,2,1.5,1.5]);p['gravity_peak_requested_sdk']=peak.tolist();p['gravity_no_clipping_model']=True
p['executor_sha256']=hashlib.sha256((root/p['executor_script']).read_bytes()).hexdigest()
for f in p['additional_artifacts_sha256']:p['additional_artifacts_sha256'][f]=hashlib.sha256((root/f).read_bytes()).hexdigest()
path=root/'results/mit_daily_20261109/v4_parking_plan.json';path.write_text(json.dumps(p,indent=2)+'\n');print(hashlib.sha256(path.read_bytes()).hexdigest())
