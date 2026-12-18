"""Offline controls for the existing constructor, not new runtime admission."""
import ast,json
from pathlib import Path
import numpy as np
s=Path('simulation/viewpoint10.py');tree=ast.parse(s.read_text());cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='MetricView');fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='__init__');ns={'np':np};exec(compile(ast.Module(body=[fn],type_ignores=[]),str(s),'exec'),ns)
def invoke(rgb,z,sid):
 o=type('View',(),{})();ns['__init__'](o,rgb,z,np.eye(4),dict(fx=1,fy=1,ppx=.5,ppy=.5),sid,'test','synthetic_control','camera');return o
out={}
for name,rgb,z,sid in [('mismatched_rgb',np.zeros((1,1,3)),np.ones((2,2)),'id'),('missing_identity',np.zeros((2,2,3)),np.ones((2,2)),'')]:
 try:invoke(rgb,z,sid)
 except ValueError:out[name]='rejected'
 else:raise AssertionError(name)
a=invoke(np.zeros((2,2,3)),np.array([[1.,0.],[float('nan'),-1.]]),'id');assert a.valid.tolist()==[[True,False],[False,False]];out['invalid_depth']='excluded by valid mask; not converted into known free space'
print(json.dumps(out,indent=2))
