"""Independent sufficient separation proof on each sampled pose via separating axes."""
import json,sys
from pathlib import Path
import numpy as np
from scipy.spatial import ConvexHull
import mujoco as mj
from r01_shadow import Static,samples
from rua_r05.signal_history import one,check


def audit(root):
    s=Static(root/'actual.xml')
    m,d=s.m,s.d
    check(m.geom(88).name=='basket_1_g2' and m.geom(71).name=='gripper0_finger2_collision','pair')
    check(m.geom_type[88]==mj.mjtGeom.mjGEOM_BOX and m.geom_type[71]==mj.mjtGeom.mjGEOM_MESH,'geometry')
    mesh=m.geom_dataid[71]
    start=m.mesh_vertadr[mesh]
    vertices=m.mesh_vert[start:start+m.mesh_vertnum[mesh]].astype(float)
    hull=ConvexHull(vertices)
    normals=hull.equations[:,:3]
    edges=vertices[hull.simplices]-vertices[np.roll(hull.simplices,1,axis=1)]
    edges=edges.reshape(-1,3)
    vertices=vertices[hull.vertices]
    path=one(e['joints'] for e in map(json.loads,one(root.glob('?'*32+'.jsonl')).read_bytes().splitlines())
             if e['kind']=='workspace_plan')
    t=list(map(json.loads,(root/'evaluation/trace.jsonl').read_bytes().splitlines()))
    q=np.array(t[9]['state'][1:m.nq+1])
    def measure():
        s.reset(q)
        local=(vertices@d.geom_xmat[71].reshape(3,3).T+d.geom_xpos[71]-d.geom_xpos[88])@d.geom_xmat[88].reshape(3,3)
        R=d.geom_xmat[71].reshape(3,3).T@d.geom_xmat[88].reshape(3,3)
        cross=np.cross((edges@R)[:,None],np.eye(3)).reshape(-1,3)
        axes=np.vstack([np.eye(3),normals@R,cross])
        norm=np.linalg.norm(axes,axis=1)
        axes=axes[norm>1e-12]/norm[norm>1e-12,None]
        v=local@axes.T
        return 1000*np.max(np.maximum(v.min(0),-v.max(0))-np.abs(axes)@m.geom_size[88])
    vals=[]
    for j in samples(np.asarray(path),.003):
        q[:7]=j
        vals.append(measure())
    distances={str(v):1000*mj.mj_geomDistance(m,d,88,71,v,None) for v in (1.,.1,.02,.01,.005)}
    end=np.array(t[-1]['state'][1:m.nq+1])
    q[:7]=end[:7]
    fixed=measure()
    q[7:9]=end[7:9]
    return dict(run=root.name,min_lower_bound_mm=min(vals),end_lower_bound_mm=vals[-1],
                query_mm=distances,actual_arm_initial_jaw_mm=fixed,actual_arm_actual_jaw_mm=measure())


if __name__=='__main__':
    print(json.dumps([audit(Path(p))for p in sys.argv[1:]],indent=2))
