"""Exercise the historical reader only against the original C2 measurements."""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import os
import sys
import json

import numpy as np

from general09 import patches
from .reference import Referenced,Predicted,source,bind,relate
from .change_controls import load_views,load_bundle
from .effects import read


def check(d):
    reg=read(d/'registration.json')
    root=Path('runs')/reg['run']
    calls=read(d/'calls.json')['calls']
    s=calls[0]['reply']
    preview=calls[2]
    before=preview['args']
    sid,cam,index=(before[k] for k in ('snapshot_id','view','index'))
    p=calls[3]
    key=p['args']['preview_id']
    assert key in [o['preview_id'] for o in preview['reply']['options']]
    obs,=[o for o in load_views(root,sid) if o.identity.camera==cam]
    assert sid==s['snapshot_id']
    members=[]
    surf=patches((obs.rgb,obs.view.depth,np.asarray(obs.view.source['T_base_camera'])),cam,members=members)
    assert surf==s['surfaces'][cam]
    def current(x):
        if x!=sid:
            raise ValueError('stale')
    # Read-side namespace only, with no hidden evaluator state, dispatch or dynamics.
    public=SimpleNamespace(run=root,current=current,previews={key:(sid,cam,index)},
             ops=[],views=s['surfaces'],cameras_by_id={(sid,cam):obs},members={cam:members},
             d=SimpleNamespace(time=obs.identity.time_s))
    original=source(public,p['tool'],p['args'])
    assert original.index==index
    assert not original.attempt
    r=p['reply']
    anchor=bind(original,r)
    assert anchor and anchor.attempt==r['attempt_id']
    for bad in (dict(attempt_id=None),dict(operation_number=3),dict(observation_before='wrong'),
                dict(status='stopped'),dict(halted=True),dict(partial=True),dict(execution_unknown=True)):
        assert not bind(original,dict(r,**bad))
    yy,xx=members[index]
    x,y=int(xx[0]),int(yy[0])
    public.targets={'opaque':({},dict(source={'snapshot_id':sid,'camera':cam},index=None,pixel=[x,y]))}
    pix=source(public,'execute_robot_action',dict(contact_ref='opaque',gripper_command='close'))
    assert pix.region[0]==1 and pix.pixel==(x,y) and np.array_equal(pix.xyz,obs.view.xyz[y,x])
    result={}
    for k in (4,6):
        z=calls[k]['reply']
        frames=load_bundle(root,z['snapshot_id'])
        args=(z['surfaces'],z['tcp_position_base_m'])
        data=relate(anchor,frames,*args)
        assert data['past']['snapshot']==sid and anchor.frame.sid!=frames[0].sid
        for altered in (dict(run='other'),dict(ts=anchor.frame.ts),dict(sid=sid),dict(operation=0)):
            try:
                relate(anchor,tuple(replace(v,**altered) for v in frames),*args)
            except ValueError:
                pass
            else:
                raise AssertionError('unrelated')
        result[str(k)]=data
    assert len(result['4']['views'][cam]['current_surface_offsets_mm'])==1
    assert len(result['6']['views'][cam]['current_surface_offsets_mm'])==2
    assert result['4']['views']['d435']['valid_rays']>0
    return dict(run=reg['run'],pixel=pix.pixel,separate_source=True,wrong_bindings=7,
                unrelated_measurements=8,observations=result)


if __name__=='__main__':
    models=[cls(task='check',semantic_port=0) for cls in (Predicted,Referenced)]
    assert models[0].setup()==models[1].setup()
    assert all(getattr(models[0],n)==getattr(models[1],n) for n in
               ('writes','system','sim_class','snapshot_context','profile'))
    data=[check(p) for p in sorted(Path(sys.argv[1]).glob('paired-*'))]
    assert len(data)==3
    Path(os.environ['R04_OUTPUT'],'anchors.json').write_text(json.dumps(data,indent=2,allow_nan=False))
    print(len(data),'sources',data[0]['observations']['6']['views'])
