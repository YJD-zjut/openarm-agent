"""Offline fixture-only regression and source geometry verification."""
import json,subprocess,math
from pathlib import Path
import numpy as np
import mujoco
from r03e_boxes import adapt,ROOT,FRESH,layout
old={}
exec(compile(subprocess.check_output(['git','show','a393aa5e:simulation/r03e_boxes.py'],text=True),'old-fixture','exec'),old)
source=Path('runs/919fc9dc83cd4bb6a9a585d07eebf543/source.xml')
if not source.exists():
    source=next(Path('runs').glob('a7ffc*/source.xml'))
xml=source.read_text()
for key in ('E02','E05',*old['FRESH']):
    assert adapt(xml,key)==old['adapt'](xml,key),key
run=Path(Path(__file__).with_name('source-run.txt').read_text())
m=mujoco.MjModel.from_xml_path(str(run/'actual.xml'))
baseline=mujoco.MjModel.from_xml_string(adapt(xml,'R04F'))
assert m.nbody==baseline.nbody and m.ngeom==baseline.ngeom
assert np.array_equal(m.body_mass,baseline.body_mass)
inactive=[]
for name in ('basket_1_main','salad_dressing_1_main','alphabet_soup_1_main','cream_cheese_1_main','milk_1_main'):
 b=m.body(name).id
 geoms=np.flatnonzero(m.geom_bodyid==b)
 assert len(geoms)>0
 assert not m.geom_contype[geoms].any() and not m.geom_conaffinity[geoms].any()
 assert not m.geom_rgba[geoms,3].any()
 assert m.body_gravcomp[b]==1
 inactive.append(name)
for b in range(m.nbody):
 if m.body(b).name.startswith(('robot0_','gripper0_','mount0_')):
  ids=np.flatnonzero(m.geom_bodyid==b)
  for field in ('geom_contype','geom_conaffinity','geom_size','geom_pos','geom_quat'):
   assert np.array_equal(getattr(m,field)[ids],getattr(baseline,field)[ids]),field
a,b=FRESH['R05W']
print(json.dumps(dict(old_scene_xml_exact=len(old['FRESH'])+2,robot_and_target_masses_unchanged=True,
 inactive_distractors=inactive,centers_m=[a[:2],b[:2]],
 center_distance_m=math.dist(a[:2],b[:2]),scope='Scene intervention only; no reachability or grasp success claim.'),indent=2))
