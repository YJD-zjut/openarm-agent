"""Offline RGB-D boundary diagnostic. Static forwarding/rendering, no integration."""
import json
from pathlib import Path
from hashlib import sha256
import numpy as np
import mujoco as mj


def compare(root,packet,steps):
    root=Path(root)
    names=['actual.xml',f'{packet}.npz','evaluation/trace.jsonl','source.jsonl']
    hashes={n:sha256((root/n).read_bytes()).hexdigest() for n in names}
    m=mj.MjModel.from_xml_path(str(root/'actual.xml'));d=mj.MjData(m)
    z=np.load(root/f'{packet}.npz',allow_pickle=False)
    sources=list(map(json.loads,(root/'source.jsonl').read_text().splitlines()))
    source=next(s for s in sources if s['packet']==packet)
    assert source['last_step']==int(z['steps']) and source['sim_time']==float(z['time'])
    trace=list(map(json.loads,(root/'evaluation/trace.jsonl').read_text().splitlines()))
    opt=mj.MjvOption();opt.geomgroup[0]=0;opt.sitegroup[:]=0
    rows=[]
    with mj.Renderer(m,384,384) as r:
        r.enable_depth_rendering()
        for step in steps:
            state=trace[step-1]['state']
            assert trace[step-1]['step']==step
            d.qpos[:]=state[1:1+m.nq];mj.mj_forward(m,d)
            r.update_scene(d,camera='agentview',scene_option=opt)
            out=r.render().copy();base=z['agentview_z'];diff=out-base
            rows.append(dict(step=step,time=state[0],
                        depth188_244=float(out[244,188]),stored188_244=float(base[244,188]),
                        mae_mm=float(np.mean(abs(diff)))*1000,
                        pixels_over1mm=int(np.sum(abs(diff)>.001)),
                        stored_patch=base[243:246,187:190].tolist(),
                        rendered_patch=out[243:246,187:190].tolist()))
    return dict(run=root.name,source=source,rows=rows,input_sha256=hashes,
                scope='Privileged static developer diagnostic. Pixel was chosen for prior ray disagreement; not a blind accuracy test. No policy input.')


if __name__=='__main__':
    import sys
    print(json.dumps(compare(sys.argv[1],int(sys.argv[2]),[int(x) for x in sys.argv[3:]]),indent=2))
