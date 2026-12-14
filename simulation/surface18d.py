"""Post-hoc D2 terminal opportunity: no model; unchanged physical limits."""
from trial18c import *
from route17c import Auto
from stats17b import R,read
from scipy.ndimage import distance_transform_edt, binary_closing
import numpy as np,sys
def region(d):
    z=d['agentview_z'];T=d['agentview_T'];K=d['agentview_K']
    y,x=np.indices(z.shape)
    pts=np.stack([(x-K[0,2])*z/K[0,0],(y-K[1,2])*z/K[1,1],z],2)@T[:3,:3].T+T[:3,3]
    surf=float(d['surface'])
    ok=np.isfinite(pts).all(2)&(z>0)&(abs(pts[:,:,2]-surf)<.003)
    grid=np.zeros((401,401),bool)
    ij=np.rint(pts[ok,:2]*200).astype(int)+200
    grid[tuple(ij[((ij>0)&(ij<400)).all(1)].T)]=True
    dist=distance_transform_edt(binary_closing(grid,iterations=1))
    pos=np.array(np.unravel_index(dist.argmax(),grid.shape))
    if dist.max()<16:raise ValueError('insufficient visible clearance')
    if "near" in sys.argv:
        cells=np.argwhere(dist>=16)
        pos=cells[np.linalg.norm((cells-200)/200-d["eef"][:2],axis=1).argmin()]
    return dict(center_xy_m=((pos-200)/200).tolist(),high_m=surf,visible_radius_m=float(dist[tuple(pos)]/200),uncertainty='visible plane only, support and reach not guaranteed')
src=R/read(R/'B18c/D1/run.json')['run']
h=read(src/'history.json')
t={x['id']:x['function'] for m in h for x in m.get('tool_calls') or []}
root=R/('near18d' if 'near' in sys.argv else 'surface18d');root.mkdir()
cfg=dict(initial=0,fixture14=1801)
task=Planned(root,'D1',cfg,'forced',None);task.setup()
s=Auto(cfg);ids={};row=dict(run=s.run.name,calls=[])
try:
    for c in read(src/'events.json')['calls']:
        if c['i']>=11: break
        n=c['tool'];old=c['result']
        a=json.loads(t[c['id']]['arguments'])
        for k in a:
            if k.endswith('_id'):a[k]=ids.get(a[k],a[k])
        try:z=task.call(s,n,a,None)
        except (KeyError,ValueError) as ex:
            if 'error' not in old:raise
            z={'error':str(ex)}
        row['calls'].append(dict(tool=n,args=a,result=z))
        for k in ('id','snapshot_id'):
            if k in old:ids[old[k]]=z[k]
        for x,y in zip(old.get('options',[]),z.get('options',[]),strict=True):ids[x['preview_id']]=y['preview_id']
    z=region(s.data);z['id']='surface_'+s.snap[:12];row['surface']=z; print(z,flush=True)
    s.items[z['id']]=(np.array(z['center_xy_m']),z['high_m'],[])
    a=dict(snapshot_id=s.snap,target_id=z['id'],after_operation=s.ops)
    z=task.call(s,'place_on_support',a,None)
    row['calls'].append(dict(tool='place_on_support',args=a,result=z))
finally:
    s.close()
    (task.slot/'run.json').write_text(json.dumps(row))
    (task.slot/'source.json').write_text(json.dumps(dict(run=src.name,step=99)))
