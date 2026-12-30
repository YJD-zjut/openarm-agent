"""Isolated matched midpoint vs one descent. No change to limits or control law."""
import sys,json,subprocess,hashlib
import numpy as np
from pathlib import Path
from rua_r08.route_probe import Session,Body,config,pins
from rua_r06.reconcile import lines,check
from rua_r05.exchanges import panda
from rua_r05.placement_windows import verify_boxes
from rua_r08.landing import records

P=Path('runs/1b338743ab484565b311781801c2fd77')
TRACE='evaluation/trace.jsonl'

def prepare():
    h={k:v for v,k in (l.split('  ',1) for l in Path('rua_r08/results/R08S014/originals.sha256').read_text().splitlines())}
    for file in (next(P.glob('?'*32+'.jsonl')),P/'control/audit.jsonl',P/'evaluation/a11.jsonl',P/'actual.xml',P/TRACE):
        check(hashlib.sha256(file.read_bytes()).hexdigest()==h[str(file.relative_to('runs'))],'hash')
    ev,ops,a=records(P)
    panda(ev,ops)
    verify_boxes(P/'actual.xml','R08Z')
    last=ops[-1]
    check(ev[-1]['locked'] and not ev[-1]['unknown'] and last['cmd']['until_support'] and last['start']==126 and last['error']=='endpoint_residual','baseline')
    check(all(not o['error'] and not o['errors'] for o in ops[1:-1]),'prefix')
    return {e['id']:e for e in ev},ops

def run(tag):
    check(tag=='R08T009A','tag')
    by,ops=prepare()
    trace=(P/TRACE).read_bytes().splitlines()
    pins()
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(role='developer midpoint',source=P.name,tag=tag,model_calls=0,code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()),f)
    b=Body(config('R08Z',paced=True))
    try:
        check((b.run/'actual.xml').read_bytes()==(P/'actual.xml').read_bytes(),'xml')
        from rua_r05.world_delta import WorldDeltaMixin
        class Delta(WorldDeltaMixin,Session):pass
        s=Delta(b,'conditional')
        try:
            s.source='replay'
            for i,o in enumerate(ops[1:-1]):
                a=by[by[o['receipt']['execution']]['decision']]['intent']
                check(a['name'] in ('move','maintain_pose','gripper'),'intent')
                r=s.actor('prefix-'+str(i),a['name'],a['args'])
                print(i,r['status'],r.get('reason'),flush=True)
                check(not s.unknown and not s.current()['locked'] and r['status']=='motion_completed','prefix interrupted')
                check(lines(b.run/'control/audit.jsonl')[-1]['cmd']==o['cmd'] and (b.run/TRACE).read_bytes().splitlines()==trace[:o['end']],'match')
            s.source='deterministic'
            s.event('matched_prefix',source=P.name,steps=126)
            goal=ops[-1]['cmd']
            mid=np.mean([s.current()['eef'],goal['xyz']],axis=0).tolist()
            for i,point in enumerate((mid,goal['xyz'])):
                r=s.actor('contrast-'+str(i),'lower_until_support',dict(xyz_m=point,orientation=dict(quat_xyzw=goal['quat'])))
                print(i,r['status'],r.get('reason'),s.unknown,flush=True)
                if s.unknown or s.current()['locked'] or r['status']!='motion_completed' or s.current()['contact_checks']['supported']:break
        finally:s.close()
    finally:b.close()

def score(p):
    _,ops=prepare()
    check((p/TRACE).read_bytes().splitlines()[:126]==(P/TRACE).read_bytes().splitlines()[:126],'prefix')
    def stats(path):
        e,a,x=records(path)
        panda(e,a)
        rows=[v for v in x if v['key'][0] in {o['receipt']['execution'] for o in a[6:]}]
        return dict(run=path.name,segments=[dict(cmd=o['cmd'],steps=o['end']-o['start'],error=o['error'],status=o['receipt']['status']) for o in a[6:]],
          locked=e[-1]['locked'],samples=len(rows),opposed_air=sum(bool(v['facts']['opposed_recent'] and not v['facts']['supported']) for v in rows),
          terminal_clearance_mm=1000*rows[-1]['objects']['19']['clearance'],same_endpoint=a[-1]['cmd']==ops[-1]['cmd'],
          terminal_error_mm=1000*np.linalg.norm(np.subtract(a[-1]['end46']['eef'],ops[-1]['cmd']['xyz'])))
    return [stats(P),stats(p)]
if __name__=='__main__':
    if sys.argv[1]=='score':print(json.dumps(score(Path(sys.argv[2])),indent=2,allow_nan=False))
    else:run(sys.argv[1])
