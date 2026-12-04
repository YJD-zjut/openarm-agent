#!/usr/bin/env python3
"""Offline reference export/check. Never imports ROS or opens CAN."""
import argparse,csv,hashlib,json,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.controllers.serial_chain_kinematics import SerialChainKinematics
p=argparse.ArgumentParser()
p.add_argument('--source',type=Path,default=ROOT/'results/mit_round1_20261105/paths_review/A.json')
p.add_argument('--output',type=Path,default=ROOT/'results/cartesian_outer_loop/A_reference.csv')
p.add_argument('--side',choices=['right','left'],default='right')
a=p.parse_args()
# Historical A is right-arm data; a mirror requires a separately reviewed definition.
if a.side!='right':p.error('Historical fixed A is right-arm only; supply a separately prepared left plan instead')
model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf',a.side)
samples=json.loads(a.source.read_text())['samples']
t=np.array([r['t'] for r in samples]);q=np.array([r['q'] for r in samples])
assert np.isfinite(q).all() and np.isfinite(t).all() and (np.diff(t)>0).all()
assert all(model.within_limits(v) for v in q)
if a.output.exists():raise SystemExit('Output exists; choose new path (no overwrite)')
a.output.parent.mkdir(parents=True,exist_ok=True)
with a.output.open('w',newline='') as f:
 w=csv.writer(f,lineterminator='\n');w.writerow(['time_s']+[f'q{i}' for i in range(1,8)]);w.writerows([[r['t'],*r['q']] for r in samples])
phases={}
for name in dict.fromkeys(r['phase'] for r in samples):
 ids=[i for i,r in enumerate(samples) if r['phase']==name];lo,hi=ids[0],ids[-1]
 phases[name]={'t_start':float(t[lo]),'t_end':float(t[hi]),'reference_xyz_end_m':model.forward(q[hi])[:3,3].tolist()}
report={'hardware_executed':False,'live_start_binding_required':True,'side':a.side,'base':'openarm_body_link0','tip':model.tip_link,'source':str(a.source),'source_sha256':hashlib.sha256(a.source.read_bytes()).hexdigest(),'reference_sha256':hashlib.sha256(a.output.read_bytes()).hexdigest(),'samples':len(q),'duration_s':float(t[-1]),'max_reference_velocity_rad_s':np.max(np.abs(np.diff(q,axis=0)/np.diff(t)[:,None]),axis=0).tolist(),'phases':phases,'warning':'Historical reference only, NOT authorization to move from current posture. No collision scene required; fresh reference/actual state and original monitor binding needed.'}
a.output.with_suffix('.manifest.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
