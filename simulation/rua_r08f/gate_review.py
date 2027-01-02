"""Only sealed camera evidence is supplied to the upstream operators.

The test joins experiment labels *after* detection. No simulator/controller.
"""
from hashlib import sha256
from io import BytesIO
import json
import lzma
from pathlib import Path
import numpy as np
from PIL import Image

from .spot import nominate
from .upstream.frame_diff import FrameDiffGate, SceneChangeMonitor

SOURCES=(*range(123,128),*range(132,142))


def feed(first,records):
    rgb,depth=first
    gate=FrameDiffGate()
    endpoint=FrameDiffGate()
    gate.commit('d415',rgb)
    endpoint.commit('d415',rgb)
    watches=[SceneChangeMonitor() for _ in range(3)]
    for i,watch in enumerate(watches):
        watch.reset_motion(rgb,None if i==0 else depth)
    rows=[]
    previous=-1
    for t,image,z in records:
        if t<=previous or image.shape!=rgb.shape or z.shape!=depth.shape:
            raise ValueError('frame order/size')
        previous=t
        # Simulation time in ms maps to this experiment's 0.001 s integrator.
        step=round(t*1000)
        state=gate.update('d415',image)
        changes=[w.check(image,step,depth_m=(None if j==0 else z),is_carrying=(j==2))
                 for j,w in enumerate(watches)]
        rows.append(dict(s=t,change=bool(state.changed),fraction=round(state.diff_pct,6),
                         rgb=changes[0].kind,depth=changes[1].kind,carrying=changes[2].kind))
    if not rows:
        raise ValueError('no observations')
    return rows,bool(endpoint.update('d415',image).changed)


def row(n):
    folder=Path('rua_r08f')/f'OF{n}'
    r=json.loads((folder/'report.json').read_bytes())
    manifest={k:v for v,k in (line.split('  ',1) for line in
                              (folder/'originals.sha256').read_text().splitlines())}
    root=Path('runs')/r['run']
    def read(part):
        p=root/part
        b=p.read_bytes()
        if sha256(b).hexdigest()!=manifest[str(p)]:
            raise ValueError(p)
        return b
    def rgb(b):
        with Image.open(BytesIO(b)) as im:
            if im.mode!='RGB':
                raise ValueError('non-RGB')
            return np.array(im)
    block=json.loads(lzma.decompress((folder/'frames.json.xz').read_bytes()))
    if block['trace_sha256']!=sha256(read('runtime.jsonl')).hexdigest():
        raise ValueError('trace')
    win=block['intervals'][0]
    if r['operations'][0]['tool']!='execute_grasp_attempt' or win['attempt']!=r['operations'][0]['attempt']:
        raise ValueError('not same action')
    frames=win['samples']
    ref=frames[0]['projected']['snapshot']
    base=read(ref+'d415.png')
    if sha256(base).hexdigest() not in r['history'][1]['image_sha']:
        raise ValueError('unseen baseline')
    def source():
        for f in frames:
            k='feedback/'+f['source']+'/'
            b=read(k+'d415.png')
            s=json.loads(read(k+'source.json'))
            info=s['public']
            if (f['chest_sha256']!=sha256(b).hexdigest() or s['run']!=r['run'] or
                    info['attempt_id']!=win['attempt'] or info['evidence_id']!=f['source'] or
                    info['sim_s']!=f['sim_s'] or info['reprojected']['snapshot']!=ref):
                raise ValueError('source')
            with np.load(BytesIO(read(k+'d415.npz')),allow_pickle=False) as data:
                from .packet import depth
                yield f['sim_s'],rgb(b),depth(data)
    result,end=feed((rgb(base),np.load(BytesIO(read(ref+'d415.npy')),allow_pickle=False)),source())
    # The following fields are for independent analysis only.
    cfg=json.loads(read('fixture_config.json'))
    visible=set(win.get('forwarded_samples',[]))
    for m,f in zip(result,frames,strict=True):
        m.update(patches=nominate(f['projected']),summary=f['source'] in visible,phase=f['phase'],scheduled=f['scheduled_active'])
    return dict(id=n,source=r['run'],version=r['code'],schedule=cfg['interval_s'],
                condition=cfg['case'],endpoint=end,frames=result)


if __name__=='__main__':
    print(json.dumps([row(n) for n in SOURCES],indent=1,allow_nan=False))
