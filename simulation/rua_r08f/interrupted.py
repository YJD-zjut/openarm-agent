"""F014 post-exit only. Validate completed prefixes without adding a synthetic end.
Partial SSE, unflushed load streams and full sessions remain distinct.
"""
import json
from pathlib import Path
import sys
import zlib
import numpy as np
from scipy.spatial.transform import Rotation
from rua_r05.exchanges import panda_links
from rua_r05.placement_windows import placement,verify_boxes
from rua_r06.session_cost import received
from rua_r08f.ledger import completed_streams,owners,check,lines,digest,export


def tail(root,events):
    pre,send=events[-2:]
    check((pre['kind'],send['kind'])==('preflight','stream_send'),'pending suffix')
    i=pre['turn']
    wire=root/f'{i}.wire'
    check(i==send['turn'] and pre['wire']==digest(wire) and not (root/f'{i}.response').exists()
          and len(list(root.glob('*.wire')))==i==len(list(root.glob('*.sse'))),'tail count or hash')
    parts=(root/f'{i}.sse').read_bytes().splitlines()
    check(all(b'[DONE]' not in p for p in parts),'finished stream')
    chunks=[json.loads(p[5:]) for p in parts if p.startswith(b'data:')]
    check(len({x['id'] for x in chunks})==1 and not any(x.get('usage') or any(
        r['finish_reason'] for r in x['choices']) for x in chunks),'unexpected usage or finish')
    return dict(pending=i,wire=pre['wire'],sse_frames=len(chunks),usage=None,
                charge_before=pre['spent'],committed=False)


def loads(p,steps,slot):
    """Only complete lines. No reconstruction of missing gzip trailer or checksums."""
    dec=zlib.decompressobj(31)
    b=dec.decompress(p.read_bytes())
    rows=list(map(json.loads,b.split(b'\n')[:-1]))
    check(0<len(rows)<=steps*25 and all(abs(x['post_s']-(i+1)*.002)<1e-8 and
                int(x['target'])==slot for i,x in enumerate(rows)),'load prefix')
    return dict(rows=len(rows),unavailable=steps*25-len(rows),gzip_eof=dec.eof)


def audit(write=False):
    job=Path('runs/r08-jobs/R08SF014')
    root=Path('runs')/Path((job/'log').read_text().splitlines()[0]).name
    check(root.name=='f94c84772d4a49978b024b23766cd550' and 'Stopped ' in (job/'unit.txt').read_text(),'source')
    ev=lines(next(root.glob('?'*32+'.jsonl')))
    pending=tail(root,ev)
    charged=ev[:-2]
    cost=received(root,charged)
    check(pending['charge_before']==cost['main']['total'] and not list((root/'r07-opinion').glob('*.wire')),'cost')
    owned=owners(charged,root.name,root)
    streams=completed_streams(root,charged)
    ops=lines(root/'control/audit.jsonl')
    linked=panda_links(charged,ops)
    isolated,=[s for s in ev if s['kind']=='isolated']
    check(ops[-1]['receipt']['execution']==isolated['receipt']['execution'] and
          ops[-1]['receipt']['status']==isolated['receipt']['status']=='interrupted' and
          not any(x['kind']=='dispatch' for x in ev[ev.index(isolated):]),'isolation')
    verify_boxes(root/'actual.xml','R08Z')
    phys=lines(root/'evaluation/a11.jsonl')
    frames=lines(root/'evaluation/trace.jsonl')
    n=ops[-1]['end']
    check(n==len(frames) and len(phys)==25*n+len(ops) and
          [round(x['time']*20) for x in phys if x['terminal']]==[x['end'] for x in ops],'sample coverage')
    segments=[]
    for op in ops[1:]:
        a,b=op['start'],op['end']
        cmd,obs=op['cmd'],op['end46']
        q7=[r['state'][7] for r in frames[a:b]]
        segments.append(dict(steps=[a,b],action=op['action'],xyz=cmd['xyz'],status=op['error'],
            err_mm=1000*np.linalg.norm(np.subtract(obs['eef'],cmd['xyz'])),
            err_deg=np.rad2deg((Rotation.from_quat(cmd['quat'])*Rotation.from_quat(obs['quat']).inv()).magnitude()),
            q7_rad=[min(q7),max(q7)]))
    start=next(i for i,v in enumerate(phys) if v['terminal'])
    first=ops[-1]['receipt']['first']
    row,=[v for v in phys if v['index']==first['sample'] and v['key'][0]==ops[-1]['receipt']['execution']]
    check(row['fingers'] and row['error'],'trigger')
    tr=dict(run=root.name,terminal_event=False,reason='unit stopped during unsealed generation; no resubmission',
        pending=pending,cost=cost,owner=owned,executions=len(linked),segments=segments,
        exposure_s_lower_bound=(ev[-1]['wall_ns']-next(x['wall_ns'] for x in ev if 'wall_ns' in x))/1e9,
        pressure_MiB=max(int(x.split(',')[1].split()[0]) for x in (job/'gpu.csv').read_text().splitlines()[1:] if 'MiB' in x),
        contact=dict(witness=first,fingers=row['fingers'],error=row['error'],time_s=row['time']),
        answer_turns=[x['turn'] for x in ev if x['kind']=='answer'],
        phase2_after=[x['after_turn'] for x in ev if x['kind']=='research_followup'],
        slot19=placement(phys[start:],19),slot21=placement(phys[start:],21),
        loads={str(k):loads(root/f'evaluation/{name}.jsonl.gz',n,k) for k,name in [(19,'loads'),(21,'loads-21')]})
    print(json.dumps({k:v for k,v in tr.items() if k in ('cost','contact','loads','pending','pressure_MiB')},indent=1))
    if write:
        dest=Path('rua_r08f/F014')
        dest.mkdir()
        files=[Path('runs/g-attempt-R08SF014'),job/'log',job/'gpu.csv',job/'unit.txt',
               Path('runs/r08-memory/SF014.jsonl'),Path('runs/R08SF014-launch.log')]
        tr['archive']=export(root,files,dest,{root/f'{i}.wire' for i in (1,52,53,76,77,80)})
        for name,data in [('report',tr),('streams',streams)]:
            (dest/(name+'.json')).write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')


if __name__=='__main__':audit('--export' in sys.argv[1:])
