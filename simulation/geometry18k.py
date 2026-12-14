"""Restricted orange-package proxy. Legal color and depth; no privileged identity."""
from track18j import *
def measure(p,d):
    g=next(x for x in read(p/'events.json')['calls'] if x['tool']=='execute_grasp_attempt')
    f=next(x for x in read(p/'events.json')['calls'] if x['tool']=='place_on_support')
    oid=f['args']['target_id'] if 'args' in f else next(json.loads(x['function']['arguments'])['target_id'] for m in read(p/'history.json') for x in m.get('tool_calls',[]) if x['id']==f['id'])
    assert read(p/(oid+'.json'))['source']['camera']=='agentview'
    for path in p.glob('*.npz'):
        with np.load(path) as a:
            if 'agentview' in a and int(a['steps'])==g['result']['after']['steps']:
                b=dict(a);break
    mask=np.array(Image.open(p/(oid+'.png')))>0
    t=track(b,d,mask)
    src=cloud(b,'agentview')[mask]
    top=src[src[:,2]>np.percentile(src[:,2],95)-.035,:2]
    lo,hi=np.percentile(top,[2,98],axis=0)
    half=(hi-lo)*500
    xyz=cloud(d,'agentview')
    h,s,v=cv2.split(cv2.cvtColor(d['agentview'],cv2.COLOR_RGB2HSV))
    m=(h>7)&(h<36)&(s>115)&(v>60)&(xyz[:,:,2]>b['surface']+.04)&(xyz[:,:,2]<b['surface']+.16)
    # Local strip along the receiving region, assumes translations along X.
    pts=xyz[m & (abs(xyz[:,:,1]-(lo[1]+hi[1])/2)<.12)]
    rel=dict(status='unknown')
    if len(pts)>=40 and t['status']=='estimated':
        xy=1000*np.median(pts[:,:2],axis=0)-((lo+hi)*500+t['xy_mm'])
        rel=dict(status='estimated',orange_patch_minus_current_basket_center_xy_mm=xy.round().tolist(),basket_outer_half_span_xy_mm=half.round().tolist())
    return b,t,rel
def rule(rel):
    if rel['status']!='estimated':return 'recheck'
    margin=np.array(rel['basket_outer_half_span_xy_mm'])-abs(np.array(rel['orange_patch_minus_current_basket_center_xy_mm']))
    return 'confirm' if min(margin)>15 else 'recover' if min(margin)<-15 else 'recheck'
