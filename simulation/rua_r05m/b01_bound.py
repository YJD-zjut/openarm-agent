"""Joint-axis triangle inequality certificates. Optimize only to find a witness."""
from rua_r05m.b01 import *
from model import make
from plan import mj
from scipy.optimize import minimize
a=json.loads((out.parent/'M04-B01A/audit.json').read_bytes())
m=make(read('config.json'))
d=mj.MjData(m)
d.qpos[:]=a['qpos']
mj.mj_forward(m,d)
T=fk(d)
anchor=d.xanchor[9:16].copy()
axis=d.xaxis[9:16].copy()
assert all(m.jnt_type[9:16]==mj.mjtJoint.mjJNT_HINGE)
def lengths(c):
    return np.linalg.norm(np.diff(c,axis=0),axis=1)
def points(t):
    return anchor+t[:,None]*axis
def excess(t):
    c=points(t)
    return lengths(c).sum()-np.linalg.norm(c[0]-np.r_[.5,0,.45]-c[-1]+T[:3,3])
# Adjacent axis points are rigid relative to one another in each link.
opt=minimize(excess,np.zeros(7),method='Powell',bounds=[(-.2,.2)]*7)
t=opt.x
c=points(t)
offset=T[:3,:3].T@(c[-1]-T[:3,3])
for q in np.random.default_rng(31).uniform(*m.jnt_range[9:16].T,size=(32,7)):
    d.qpos[9:16]=q
    mj.mj_forward(m,d)
    b=d.xanchor[9:16]+t[:,None]*d.xaxis[9:16]
    np.testing.assert_allclose(b[0],c[0],atol=1e-11,rtol=0)
    np.testing.assert_allclose(lengths(b),lengths(c),atol=1e-11,rtol=0)
    np.testing.assert_allclose(fk(d)[:3,:3].T@(b[-1]-fk(d)[:3,3]),offset,atol=1e-11,rtol=0)
rows=[]
for r in a['probes']:
    R=T[:3,:3]
    if r['tilt']=='normal':R=Rot.align_vectors([-axes[:,2]],[R[:,2]])[0].as_matrix()@R
    R=Rot.from_euler('z',r['yaw'],degrees=True).as_matrix()@R
    dist=np.linalg.norm(np.r_[r['xy'],r['z']]+R@offset-c[0])
    rows.append(dict(**r,shortfall_m=dist-lengths(c).sum(),ik_tolerance_m=.0001+np.linalg.norm(offset)*.0001/.16))
report=dict(anchors=anchor.tolist(),axis=axis.tolist(),t=t.tolist(),tcp_local=offset.tolist(),first=c[0].tolist(),lengths=lengths(c).tolist(),rows=rows)
(out/'audit.json').write_text(json.dumps(report,indent=2))
for x in [.5,.6]:print(x,min(r['shortfall_m'] for r in rows if r['xy'][0]==x),max(r['ik_tolerance_m'] for r in rows))
print(t,offset,c[0],lengths(c).sum())
