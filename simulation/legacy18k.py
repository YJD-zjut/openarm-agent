"""Post-hoc shortcut check using stale vs refreshed basket center for same observed patch."""
from study18k import *
from track18j import frames
def check(name,z,r):
    if r['status']!='estimated':print(name,'unknown');return
    old=dict(r)
    key='orange_patch_minus_current_basket_center_xy_mm'
    old[key]=(np.asarray(r[key])+z['xy_mm']).tolist()
    print(name,old[key],rule(old),r[key],rule(r))
for k,g,f in cells():
    name=f'{k}_{g}_{f}';v=read(base/'decisions'/name/'features.json')
    check(name,v['t'],v['r'])
for k,g in [('J','IV'),('J3','IX'),('J4','JB'),('J5','JB'),('J4','JC'),('J5','JC')]:
    p=Path('runs')/read(Path('runs')/(g+'18f')/k/'run.json')['run']
    b,a,_=frames(p);b,z,r=measure(p,a)
    check(k+g,z,r)
