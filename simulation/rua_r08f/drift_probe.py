"""F211. Five independent passive simulations, no RPC, model, policy or arm command."""
import json
import os
from pathlib import Path
import sys
import numpy as np
from PIL import Image

from backend import put
from general09 import patches
from rua_r08m.effects import solve,read
from .desktop import local_actor
from .impulse import body,SCHEDULE,START_MS
from .target_track import PatchTrack


TIMES=(450,950,1200,1450,1700)


def run():
    from mujoco import mj_versionString
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF211' and mj_versionString()=='3.6.0'
    a=local_actor('samples','receipts','seeded',workspace='coder')
    cfg=a.setup()[0]
    for name in SCHEDULE:
        s=body(a.sim_class,name)(cfg)
        print(name,s.run.name,flush=True)
        try:
            refs=[]
            for t in TIMES:
                s.step(t-round(s.d.time*1000))
                refs.append(s.get_robot_snapshot()['snapshot_id'])
                assert not s.locked and not s.ops and not s.stages
            put(job/(name+'.json'),dict(run=s.run.name,ids=refs,model_calls=0))
        finally:
            s.close()


def frame(p,sid):
    info=read(p/(sid+'.json'))['frames']['d415']
    f=(np.asarray(Image.open(p/(sid+'d415.png'))),np.load(p/(sid+'d415.npy')),
       np.array(info['T_base_optical']))
    return f,info['sim_time']


def force_evidence(path,case):
    f=path/'environment.jsonl'
    rows=[json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []
    j,n=SCHEDULE[case]
    assert [x['t_ms'] for x in rows]==list(range(START_MS,START_MS+n))
    assert all(x['run']==path.name and x['body']==j and x['base_N_Nm']==[1.,0,0,0,0,0] for x in rows)
    return dict(sim_start_ms=START_MS,body=j,ticks=n,total_Ns=n*.001)


def verify():
    from .openarm_audit import digest
    job=Path('runs/r08-jobs/R08OF211')
    assert __debug__ and (job/'exit').read_text().strip()=='0' and (job/'end').exists()
    files=[Path('runs/R08OF211-launch.log'),*(k for k in job.rglob('*') if k.is_file())]
    results=dict(code=(job/'code').read_text().strip(),passive={},model_calls=0)
    for name in SCHEDULE:
        ref=read(job/(name+'.json'))
        path=Path('runs',ref['run'])
        assert len(ref['ids'])==len(TIMES) and not read(path/'operations.json')
        files.extend(k for k in path.rglob('*') if k.is_file())
        force=force_evidence(path,name)
        tracks=[]
        for i,(ms,sid) in enumerate(zip(TIMES,ref['ids'],strict=True)):
            f,at=frame(path,sid)
            assert round(at*1000)==ms
            items=patches(f,'d415',members=(masks:=[]))
            if not i:
                a=PatchTrack(f,sid,0,items[0],masks[0])
                patch=items[0]
            row=a.observe(f,sid,at)
            row.update(visible=[dict(top=v['top'],span=v['span'],rgb=v['rgb']) for v in items])
            tracks.append(row)
        # Truth enters only here, after all nonprivileged measurements are complete.
        groups=solve(path)
        assert len(groups['block0'])==TIMES[-1]
        with np.load(path/'physics.npz') as phys:
            assert np.all(phys['ctrl']==phys['ctrl'][0])
            moves={}
            for k,start in read(path/'layout.json').items():
                p=phys['qpos'][44:,start:start+3]
                moves[k]=dict(delta_mm=((p[-1]-p[0])*1000).tolist(),
                              peak_height_mm=float(1000*(p[:,2].max()-p[0,2])),
                              pad_contact_ticks=sum(x['pad_pairs']>0 for x in groups[k]),
                              table_end=groups[k][-1]['table'])
            for row,ms in zip(tracks,TIMES,strict=True):
                j=read(path/'layout.json')['block0']
                delta=1000*(phys['qpos'][ms//10-1,j:j+3]-phys['qpos'][44,j:j+3])
                row['actual_mm']=delta.tolist()
                if 'delta_mm' in row:
                    row['error_mm']=float(np.linalg.norm(row['delta_mm']-delta))
        print(name,[(x['status'],round(x['actual_mm'][0],2),round(x.get('error_mm',-1),2)) for x in tracks])
        results['passive'][name]=dict(run=path.name,force=force,observed_patch=patch,tracking=tracks,physical=moves)
    dest=Path('rua_r08f/F211')
    dest.mkdir()
    put(dest/'report.json',results)
    with (dest/'originals.sha256').open('x') as f:
        for k in sorted(files):
            print(digest(k),str(k),sep='  ',file=f)


if __name__=='__main__':
    {'run':run,'verify':verify}[sys.argv[1]]()
