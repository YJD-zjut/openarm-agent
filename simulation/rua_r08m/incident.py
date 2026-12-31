"""Read only independently intact lines and images. Never fill lost samples."""
import json
import sys
import os
import math
import tarfile
import io
import zlib
import re
from hashlib import sha256
from pathlib import Path

import numpy as np
from scipy.spatial import ConvexHull
from .effects import read, brief
from .windows import pair
from rua_f.loads import channels
from model import axes


def compressed(run,name):
    raw=(run/name).read_bytes()
    dec=zlib.decompressobj(16+zlib.MAX_WBITS)
    data=dec.decompress(raw)
    lines=data.split(b'\n')
    tail=lines.pop()
    if dec.eof:
        assert not tail and not dec.unused_data
    meta=dict(bytes=len(raw),sha256=sha256(raw).hexdigest(),valid_trailer=dec.eof,
              full_lines=len(lines),suffix_bytes_excluded=len(tail))
    return lines,meta


def packets(run):
    lines,meta=compressed(run,'solve.jsonl.gz')
    log={}
    support={}
    contact_samples=[]
    last={}
    for b in lines:
        r=json.loads(b)
        k=r['target']
        t=r['solve_s']
        seq=log.setdefault(k,[])
        assert r['run']==run.name and r['frame']=='world' and abs(len(seq)*.001-t)<1.e-8
        assert abs(t+.001-r['post_s'])<1.e-8
        touch=r['contacts']
        top=[c for c in touch if c['role']=='table']
        pads={tuple(c['body']) for c in touch if c['role']=='hand'}
        hand,desk,other,squeeze=channels(r,[0,0,1])
        seq.append(dict(t=t,post=r['post_s'],stage=r['stage'],xyz=r['xyz_m'],
                tcp=r['tcp_m'],slides=r['slides_m'],mass=r['mass_kg'],v_pre=r['z_pre_m_s'],
                v_post=r['z_post_m_s'],pad_pairs=len(pads),table=len(top),
                n_other=sum(c['role']=='other' for c in touch),
                min_gap_mm=min((1000*c['gap_m']for c in top),default=None),hand_z_N=hand,
                table_z_N=desk,other_z_N=other,hand_normals_N=squeeze,residual_N=r['net_z_residual_N']))
        if len(seq)==451 or len(top)>=3:
            region=np.array([v['point_m'] for v in top])
            if len(region)>=3:
                xy=(region@axes)[:,:2]*1000
                support.setdefault(k,{})[len(seq)-1]=xy
        sig=(r['stage'],sorted(set((v['role'],tuple(v['body'])) for v in touch)))
        if last.get(k)!=sig:
            last[k]=sig
            last[k,'change']=len(seq)
        if len(seq)%10==1 or len(seq)-last[k,'change']<64 or len(seq)>len(lines)//2-10:
            contact_samples.append(b+b'\n')
    assert set(log)=={'block0','block1'}
    assert abs(len(log['block0'])-len(log['block1']))<=1
    grouped={}
    for k,seq in log.items():
        x=brief(seq[450:])
        z=support.get(k,{})
        if 450 in z and len(seq)-1 in z:
            polys=[p[ConvexHull(p).vertices] for p in (z[450],z[len(seq)-1])]
            x['contact_hull_overlap']=pair(*polys)
            x['contact_hulls_mm']=[p.tolist()for p in polys]
        x['planar_mm']=float(np.linalg.norm(((np.array(x['xyz_last'])-x['xyz_first'])@axes)[:2])*1000)
        grouped[k]=x
    meta['selected_rows']=len(contact_samples)
    return meta,grouped,b''.join(contact_samples)


def inspect(run, account):
    report=read(account)
    assert report['summary']['run']==run.name
    n=report['summary']['client_received']['count']
    assert n==len(report['rows'])-1 and (run/f'{n}.response.json').stat().st_size==0
    turns=[]
    for i in range(n):
        ans=read(run/f'{i}.response.json')
        assert ans['client_request_id']==report['rows'][i]['request_id']
        m=ans['choices'][0]['message']
        nextq=read(run/f'{i+1}.request.json')['messages']
        row=dict(turn=i,tools=[])
        for tool in m.get('tool_calls') or []:
            c=tool['id']
            rr=[r for r in nextq if r.get('role')=='tool' and r.get('tool_call_id')==c]
            o=dict(tool=tool['function']['name'],id=c,immediate_copies=len(rr))
            if len(rr)==1:
                result=json.loads(rr[0]['content'])
                o.update({k:result[k]for k in ('attempt_id','status','reason','operation_number','partial','halted',
                    'stages','error','snapshot_id','dispatched','actual_base') if k in result})
                if 'body_measurement' in result:
                    o['sim_s']=(result.get('body_measurement') or {}).get('sim_time')
                o['historical_reference']='measured_reference' in result
            row['tools'].append(o)
        if not row['tools']:
            row['answer']=m['content']
        turns.append(row)
    meta,groups,selected=packets(run)
    sweep,smeta=compressed(run,'sweep.jsonl.gz')
    smeta['last_start_s']=json.loads(sweep[-1])[0] if len(sweep)>1 else None
    frames=[]
    for path in sorted(run.glob('?'*32+'.json')):
        if not re.fullmatch('[0-9a-f]{32}',path.stem):
            continue
        snap=read(path)
        assert snap['run_id']==run.name and path.stem==snap['snapshot_id']
        frames.append(dict(snapshot=path.stem,t=snap['sim_time'],op=snap['operation_number']))
    assert frames
    return dict(run=run.name,charged=report['summary'],turns=turns,
                marker=[read(p)for p in run.glob('*.followup.json')],
                frames=sorted(frames,key=lambda f:f['t']),max_frame_s=max(f['t']for f in frames),
                missing=[f for f in ('physics.npz','events.json','operations.json','stages.json','history.json')
                    if not (run/f).is_file() or not (run/f).stat().st_size],
                solver=meta,objects=groups,sweep=smeta,
                coverage='Complete newline-delimited prefix only. Missing trailer = not a verified complete '
                'gzip stream. Contact hulls are the instantaneous projected support points, not full CAD or '
                'a new success rule. No claim about an unobserved tail or physical stop.'),selected


if __name__=='__main__':
    out=Path(os.environ['R04_OUTPUT'])
    jobs=Path(sys.argv[1])
    for n,folder in enumerate(sys.argv[2:],3):
        run=Path(folder)
        record,sel=inspect(run,jobs/'M03-R08BILL1'/f'E{n}.json')
        (out/f'E{n}.json').write_text(json.dumps(record,indent=2,allow_nan=False))
        print(n,record['max_frame_s'],record['solver'],
              [(k,round(x['planar_mm'],4),x['last_s'],x.get('contact_hull_overlap',{}).get('share_of_start'))
               for k,x in record['objects'].items()],flush=True)
        src=jobs/f'M05-R08COPY{n}'
        idx={k:h for h,k in (ln.split(maxsplit=1)for ln in (src/'client.sha256').read_text().splitlines())}
        with tarfile.open(out/f'E{n}.tar.xz','x:xz',preset=2) as tf:
            def put(name,b):
                assert not re.search(br'/(?:home|data)/|Bearer [A-Za-z0-9]|-----BEGIN .*PRIVATE KEY',b),name
                i=tarfile.TarInfo(name)
                i.size=len(b)
                tf.addfile(i,io.BytesIO(b))
            for p in sorted(run.rglob('*')):
                if not p.is_file():
                    continue
                b=p.read_bytes()
                name=run.name+'/'+p.relative_to(run).as_posix()
                assert idx[name]==sha256(b).hexdigest()
                if p.suffix in ('.json','.png','.npz'):
                    put(name,b)
            put('selected-solve.jsonl',sel)
            put('selection.txt',b'Raw complete lines per object at 10 ms + first 64 ms after stage/contact role or body changes + last 10 ms. Full files on both hosts. No recovered or invented lines.')
