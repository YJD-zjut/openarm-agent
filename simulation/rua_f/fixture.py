"""FM-P1. Kinematic plates, not robot fingers. SI, no controller or feedback."""
import gzip,json,sys
from pathlib import Path
import mujoco as mj
import numpy as np
from .loads import record,channels


def test(kind,folder):
    wall='<body pos=".097 0 .05"><geom size=".005 .12 .05"/></body>' if kind=='wall' else ''
    pads=''.join(f'<body mocap="true" pos="{sgn*.032} 0 .024"><geom size=".005 .03 .021"/></body>' for sgn in (-1,1)) if kind=='drag' else ''
    xml=f"""<mujoco><option timestep=".001" integrator="implicitfast"/>
    <default><geom type="box" friction=".12 .002 .0001" solref=".005 1"/></default>
    <worldbody><geom size=".135 .12 .01" pos="0 0 -.01"/>
    <body pos=".04 0 .0201"><freejoint/><geom size=".02 .02 .02" mass=".055"/></body>
    {wall}{pads}</worldbody></mujoco>"""
    (folder/f'{kind}.xml').write_text(xml)
    m=mj.MjModel.from_xml_string(xml)
    d=mj.MjData(m)
    roles={0:'table'}
    if pads: roles.update({2:'hand',3:'hand'})
    if kind in ('wall','edge'): d.qvel[0]=.65
    stream=[]
    with gzip.open(folder/f'{kind}.jsonl.gz','wt') as f:
        for i in range(600):
            if pads:
                half=np.interp(i,[0,100,300,400],[.032,.0246,.0246,.032])
                d.mocap_pos[:,0]=np.interp(i,[100,300],[.04,.08])+np.array([-half,half])
            t=d.time
            mj.mj_step(m,d)
            r=record(mj,m,d,{1},roles,kind,t)
            r.update(xyz=d.xpos[1].tolist(),v_post=d.qvel[:3].tolist())
            print(json.dumps(r,allow_nan=False),file=f)
            stream.append([*channels(r,[0,0,1]),*d.xpos[1],d.qvel[0],any(c['role']=='other' for c in r['contacts'])])
    a=np.asarray(stream)
    return dict(first100_table_samples=int(sum(a[:100,1]>0)),wall_samples=int(sum(a[:,8])),
                dx_mm=1000*(a[-1,4]-a[0,4]),dz_mm=1000*(a[-1,6]-a[0,6]),
                vx_min=a[:,7].min(),v_end=d.qvel[:3].tolist(),max_normal_sum_N=a[:,3].max(),
                table_at_max_squeeze_N=a[a[:,3].argmax(),1],hand_z_at_max_squeeze_N=a[a[:,3].argmax(),0])


if __name__=='__main__':
    folder=Path(sys.argv[1])
    folder.mkdir()
    print(json.dumps({k:test(k,folder) for k in ('still','edge','wall','drag')},indent=2))
