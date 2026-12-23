"""Fixed shared15 entry through actual native Self/snapshot/history, no model or task motion."""
import hashlib,json,os,subprocess,sys
from pathlib import Path

def main(cache,overlay):
 out=Path(os.environ['R04_OUTPUT']);overlay=Path(overlay).resolve();ref='419d73734435c96597bdec5f9ec896194b9bbd46'
 source='''import sys,json,base64,hashlib,os,subprocess
from pathlib import Path
import numpy as np
from rua_r05m.views_trial import ResearchViews
import rua_r05m.views_trial as entry
from rua_r05m import body_geometry,window_pixels
out=Path(sys.argv[1]);overlay=Path(sys.argv[2]);cache=sys.argv[3];ref=sys.argv[4];repo=Path(sys.argv[5]);rows=[]
assert Path(entry.__file__).resolve().is_relative_to(overlay)
for key in ('R05N01','R05N02'):
 policy=ResearchViews(key,semantic_port=19146);cfg,tools,task,budget=policy.setup();sim=policy.sim_class(cfg);policy.started(sim)
 try:
  snap=sim.get_robot_snapshot();before=(sim.d.qpos.copy(),sim.d.qvel.copy(),sim.d.ctrl.copy(),float(sim.d.time),len(sim.ops),sim.snap,sim.locked,sim.planner.allowed,sim.planner.payload)
  body=policy.call(sim,'body_geometry',{},None);execution=policy.call(sim,'execution_state',{},None);catalog=policy.call(sim,'snapshot_catalog',{},None)
  query=dict(start_s=0.,end_s=float(sim.d.time),source_kind='all',include_images=True);result=policy.call(sim,'observation_window',query,None);images=policy.images_for(sim,'observation_window',query,result)
  assert len(catalog['frames'])==2 and len(result['frames'])==2 and len(images)==4
  for row in result['frames']:
   assert row['snapshot_id']==sim.snap and row['sim_s']==sim.d.time and row['kind']=='snapshot'
   encoded=images[2*(row['image_ordinal']-1)+1]['image_url']['url'];assert hashlib.sha256(base64.b64decode(encoded.split(',',1)[1])).hexdigest()==row['image_sha256']
  assert body['run_id']==sim.run.name and body['operation_number']==0 and body['sim_s']==sim.d.time and body['executed'] is False
  assert execution['run_id']==sim.run.name and execution['sim_s']==sim.d.time and execution['physical_effect']['carrying'] is None and execution['dispatch_authorization'] is None
  denied=policy.call(sim,'review_snapshot',dict(snapshot_id='foreign',camera='d415'),None);assert denied.get('dispatched') is False
  try:policy.call(sim,'body_geometry',dict(slide_m=0),None)
  except ValueError:pass
  else:raise AssertionError('control accepted by query')
  for i,k in enumerate(('qpos','qvel','ctrl')):assert np.array_equal(before[i],getattr(sim.d,k))
  assert before[3:]==(sim.d.time,len(sim.ops),sim.snap,sim.locked,sim.planner.allowed,sim.planner.payload)
  rows.append(dict(fixture=key,run=sim.run.name,initialization_s=float(sim.d.time),task_actions=0,body=body,execution=execution,catalog=catalog,window=result,foreign_history_refused=denied,state_unchanged=True))
 finally:sim.close()
# Validate actual imported local repository Python dependencies against fixed common Git object identity, without downloading their payloads.
paths={}
for module in list(sys.modules.values()):
 f=getattr(module,'__file__',None)
 if not f:continue
 p=Path(f).resolve()
 if p.is_relative_to(repo) and p.suffix=='.py':paths[str(p.relative_to(repo))]=p
extra=['docs/v25_calibration/TRANSFORMS.json','config/scene/measured_20261130.json','integrations/codex_openarm_mcp/src/openarm_mcp/robot_actions.py']
for name in extra:paths[name]=repo/name
raw=subprocess.check_output(['git','-C',cache,'ls-tree','-r',ref,'--',*sorted(paths)],text=True);expected={line.split(chr(9),1)[1]:line.split()[2] for line in raw.splitlines()};proof=[]
for name,p in sorted(paths.items()):
 b=p.read_bytes();sha=hashlib.sha1(b'blob '+str(len(b)).encode()+bytes([0])+b).hexdigest();assert expected.get(name)==sha, 'shared source differs: '+name;proof.append(dict(path=name,git_blob=sha,sha256=hashlib.sha256(b).hexdigest()))
report=dict(contributor='Monitor',fixed_shared=ref,entry=str(entry.__file__),self_source=str(body_geometry.__file__),window_source=str(window_pixels.__file__),native_runs=rows,actual_local_dependencies_equal_shared=proof,external_runtime=os.environ['OPENARM_SIM_ROOT'],model_calls=0,sam_calls=0,task_actions=0,scope='Two native initializations and actual current Self/software-state/snapshot/history queries through fixed common entry. All imported local repository Python and three runtime config sources exact common Git bytes; fixed overlay15 previously checked. External MuJoCo/assets/environment reused, not reconstructed from common Git or real hardware. No task motion, autonomous model use, grasp, shared formal adoption or cross-body strategy-transfer claim.')
(out/'audit.json').write_text(json.dumps(report,indent=2));print('actual fixed common entry: native Self and both-camera history read verified')
'''
 (out/'native.py').write_text(source);env=dict(os.environ,PYTHONPATH=str(overlay)+os.pathsep+os.environ['PYTHONPATH'],PYTHONDONTWRITEBYTECODE='1');repo=Path(__file__).parents[2]
 subprocess.run([sys.executable,str(out/'native.py'),str(out),str(overlay),cache,ref,str(repo)],env=env,check=True)

if __name__=='__main__':
 import sys
 main(*sys.argv[1:])
