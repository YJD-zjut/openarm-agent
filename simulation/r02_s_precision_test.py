"""Boundary and actual-loop controls, no physics or model generation."""
import ast,unittest
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from scipy.spatial.transform import Rotation as R
from r02_motion_criteria import criteria,reached

class CriteriaTest(unittest.TestCase):
 def test_invalid(self):
  for v in (False,0,-1,float('nan'),float('inf'),'0.001'):
   with self.assertRaises(ValueError):criteria(dict(position_m=v,rotation_rad=.045))
  with self.assertRaises(ValueError):criteria({'position_m':.001})
 def test_actual_loop(self):
  tree=ast.parse(Path('panda11.py').read_text())
  loop,=[n for n in ast.walk(tree) if isinstance(n,ast.For) and ast.unparse(n.iter)=='range(54)' and n.orelse]
  block=compile(ast.Module(body=[loop],type_ignores=[]),'panda11.py','exec')
  for tol,initial,at,final,expected_steps,err in [(.003,.0029,0,.0029,0,''),(.001,.0029,1,.0009,1,''),(.001,.0029,55,.0029,54,'endpoint_residual'),(.001,.0029,54,.0009,54,'')]:
   calls=[]
   scope=SimpleNamespace(post54=False,motion_criteria=dict(position_m=tol,rotation_rad=.045))
   def state():return dict(eef=np.array([final if len(calls)>=at else initial,0,0]),quat=R.identity().as_quat())
   servo=SimpleNamespace(lag=np.zeros(3),propose=lambda d:(None,np.zeros(3)),record=lambda *args:None)
   ctx=dict(np=np,R=R,reached=reached,scope=scope,target=np.zeros(3),rot=R.identity(),state=state,brake=None, directed=False, pulse=False, cmd={}, paced=False, support_mode=False, history=[],servo=servo,step=calls.append,g=-1,d46=True,error='')
   exec(block,ctx)
   self.assertEqual((len(calls),ctx['error']),(expected_steps,err))
if __name__=='__main__':unittest.main()
