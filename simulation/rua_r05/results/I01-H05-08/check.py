"""Static compiled-robot/metadata checks. Never instantiate a live Sim."""
import importlib.util,json,hashlib,sys
sys.dont_write_bytecode=True
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import mujoco as mj
from model import make,ASSETS,URDF
from rua_r05m.body_geometry import query
from rua_r05m.simple_framework import SimpleFramework,SimpleRelocate

baseline=Path(__file__).parent/'baseline'
spec=importlib.util.spec_from_file_location('body_geometry_before',baseline/'body_geometry_before.py');old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
setups=[]
with patch.object(mj,'mj_step',side_effect=AssertionError('physics forbidden')),patch('socket.socket.connect',side_effect=AssertionError('network forbidden')):
 for label,cls in [('hold',SimpleFramework),('relocate',SimpleRelocate)]:
  before=json.loads((baseline/(label+'-before.json')).read_bytes());policy=cls(semantic_port=19999);after=list(policy.setup())
  assert before[0]==after[0] and before[2:]==after[2:]
  tool_changes=[]
  for a,b in zip(before[1],after[1],strict=True):
   ca=dict(a['function']);cb=dict(b['function']);name=ca['name']
   if ca!=cb:
    assert name in ('prepare_grasp_preview','body_geometry')
    assert {k:v for k,v in ca.items() if k!='description'}=={k:v for k,v in cb.items() if k!='description'}
    tool_changes.append(name)
  assert set(tool_changes)=={'prepare_grasp_preview','body_geometry'}
  cfg=after[0];m=make(cfg);d=mj.MjData(m);d.qpos[:18]=cfg.get('q0',[0,0,0,1.57,0,0,0,.044,.044]*2);mj.mj_forward(m,d)
  sim=SimpleNamespace(m=m,d=d,run=SimpleNamespace(name='static-offline'),ops=[])
  saved=[a.copy() for a in (d.qpos,d.qvel,d.ctrl)];t=d.time
  old_result=old.query(sim);actual=query(sim)
  assert {k:v for k,v in actual.items() if k not in ('physical_reference','source_code_sha256')}=={k:v for k,v in old_result.items() if k!='source_code_sha256'}
  np.testing.assert_allclose(actual['physical_reference']['up_from_gravity_base'],[0,0,1])
  m.opt.gravity[:]=0;zero=query(sim);assert zero['physical_reference']['up_from_gravity_base']is None
  assert d.time==t and all(np.array_equal(a,b)for a,b in zip(saved,(d.qpos,d.qvel,d.ctrl)))
  setups.append(dict(task=label,description_changes=tool_changes,original_numeric_query_unchanged=True,
   nonzero_gravity=actual['physical_reference'],zero_gravity_up=None,physical_time_advanced=False))
 print(json.dumps(dict(source_management=(baseline/'management-commit').read_text().strip(),
 patch_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in baseline.glob('*.patch')},
 asset_sources={str(p):hashlib.sha256(p.read_bytes()).hexdigest()for p in (ASSETS/'pedestal/bimanual.xml',URDF)},
 setups=setups,physics_steps=0,model_generations=0,
 scope='Compiled model + actual query/setup only; no live Sim/renderer/initial settling/server/hardware or autonomous benefit.'),indent=2))
