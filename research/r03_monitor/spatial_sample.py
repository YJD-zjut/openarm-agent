"""Execute existing MetricView constructor on a preserved real RGB-D snapshot."""
import ast,hashlib,json,sys
from pathlib import Path
import numpy as np
source=Path('simulation/viewpoint10.py');tree=ast.parse(source.read_text());cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='MetricView');init=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='__init__')
ns={'np':np};exec(compile(ast.Module(body=[init],type_ignores=[]),str(source),'exec'),ns)
p=Path(sys.argv[1]);z=np.load(p);result={'original_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'implementation':'unchanged AST constructor from simulation/viewpoint10.py','views':{}}
for camera in ['agentview','robot0_eye_in_hand']:
 K=z[camera+'_K'];T=z[camera+'_T'];d=z[camera+'_z'];obj=type('ReadOnlyView',(),{})()
 ns['__init__'](obj,z[camera],d,T,dict(fx=K[0,0],fy=K[1,1],ppx=K[0,2]+.5,ppy=K[1,2]+.5),'original:'+result['original_sha256'],camera,'preserved_simulation_snapshot','world')
 assert np.isfinite(obj.xyz[obj.valid]).all()
 y,x=np.argwhere(obj.valid)[len(np.argwhere(obj.valid))//2];point=obj.xyz[y,x];local=np.linalg.solve(T[:3,:3],point-T[:3,3]);uv=(K@local)[:2]/local[2]
 assert np.max(abs(uv-[x,y]))<1e-7
 result['views'][camera]=dict(valid_pixels=int(obj.valid.sum()),shape=list(d.shape),sample_pixel=[int(x),int(y)],visible_world_point_m=point.tolist(),reprojection_error_px=float(np.max(abs(uv-[x,y]))),time=float(z['time']),scope='visible surface only; not target center, complete object, collision clearance or camera-accuracy validation')
print(json.dumps(result,indent=2))
