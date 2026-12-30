"""S012 paired altitude, no extra lift or recovery. Existing protected session."""
import sys,json,subprocess,hashlib
from pathlib import Path
from rua_r08.route_probe import Body,Session,config,pins
from rua_r06.reconcile import lines,check
from rua_r05.exchanges import panda
from rua_r05.placement_windows import verify_boxes
from rua_r08.trace_plan import audit
import numpy as np
SOURCE=Path('runs/52eab999c1354e8091749e2fe0fa06c0')

def inputs():
    p=SOURCE
    ledger=next(p.glob('?'*32+'.jsonl'))
    hashes={k:h for h,k in (s.split('  ',1) for s in Path('rua_r08/results/R08S012/originals.sha256').read_text().splitlines())}
    for f in (ledger,p/'control/audit.jsonl',p/'actual.xml',p/'evaluation/trace.jsonl'):
        check(hashlib.sha256(f.read_bytes()).hexdigest()==hashes[str(f.relative_to('runs'))],'source')
    ev=lines(ledger)
    ops=lines(p/'control/audit.jsonl')
    panda(ev,ops)
    verify_boxes(p/'actual.xml','R08Z')
    check(audit(p)['paired'][0]['ref']=='p2','chosen')
    one,two=[e['record'] for e in ev if e['kind']=='workspace_plan']
    check(one['state']==two['state'] and one['snapshot']==two['snapshot'],'capture')
    for r in (one,two):
        check(r['prediction']['end'] is not None,'incomplete')
    cmd,actual=[r['prediction']['target'] for r in (one,two)]
    check(actual==ops[1]['cmd'] and cmd['quat']==actual['quat'] and cmd['xyz'][:2]==actual['xyz'][:2] and cmd['xyz'][2]!=actual['xyz'][2],'height')
    close=ops[2]['cmd']
    check(close==dict(grip=1,drive_steps=18),'jaw')
    return one['args'],cmd,close

def run(tag):
    check(tag=='R08T007','id')
    args,cmd,close=inputs()
    pins()
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(source=SOURCE.name,tag=tag,role='developer alternative p1',model_calls=0,code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()),f)
    b=Body(config('R08Z',paced=True))
    try:
        s=Session(b,'conditional')
        try:
            s.source='deterministic'
            check((b.run/'actual.xml').read_bytes()==(SOURCE/'actual.xml').read_bytes(),'xml')
            path='evaluation/trace.jsonl'
            check((b.run/path).read_bytes().splitlines()==(SOURCE/path).read_bytes().splitlines()[:10],'initial')
            for name,a,expected in [('move',args,cmd),('gripper',dict(command='close',drive_steps=close['drive_steps']),close)]:
                r=s.actor('contrast-'+name,name,a)
                print(name,r['status'],s.unknown,flush=True)
                if s.unknown or s.current()['locked'] or r['status']!='motion_completed':break
                check(lines(b.run/'control/audit.jsonl')[-1]['cmd']==expected,'goal')
        finally:s.close()
    finally:b.close()

def score(p):
    ev=lines(next(p.glob('?'*32+'.jsonl')))
    ops=lines(p/'control/audit.jsonl')
    panda(ev,ops)
    a=lines(p/'evaluation/a11.jsonl')
    rows=[x for x in a if x['action']=='close']
    if not rows:return dict(run=p.name,close=False)
    pre=a[a.index(rows[0])-1]
    hits=[r for r in rows if r['fingers']]
    pair=[r for r in hits if {h[0] for h in r['fingers'] if h[1]==19 and h[2]}.intersection({14,15}) and {h[0] for h in r['fingers'] if h[1]==19 and h[2]}.intersection({16,17})]
    return dict(run=p.name,steps=ops[-1]['end'],target=ops[1]['cmd'],tcp=pre['tcp'],pads=pre['pads'],
      receipt=ops[2]['receipt'],contact_samples=len(hits),opposed_samples=len(pair),last=rows[-1]['fingers'],
      final_support=rows[-1]['objects']['19']['links'],first_contact=hits[0]['index'] if hits else None,
      max_displacement_mm={k:max(float(np.linalg.norm(np.subtract(r['objects'][k]['xyz'],pre['objects'][k]['xyz'])))*1000 for r in rows) for k in ('19','21')})
if __name__=='__main__':
    if sys.argv[1]=='score':print(json.dumps([score(SOURCE),score(Path(sys.argv[2]))],indent=2))
    else:run(sys.argv[1])
