"""Isolated deterministic control. No policy calls."""
import gzip, json, os, subprocess, sys
from hashlib import sha256
from pathlib import Path
import numpy as np
from rua_r08.release_pair import Body, Session, pins, config, read, verify_boxes, check

SOURCE = Path('runs/aaa5fcb1ee8a4b86844bdc8695173267')
TRACE = 'evaluation/trace.jsonl'
LOAD = 'evaluation/loads.jsonl.gz'


def replay(tag):
    check(os.environ.get('EVORUA_R08F_LOADS') == 'by-slot', 'audit mode')
    hashes = {k:h for h,k in (l.split('  ',1) for l in Path(
        'rua_r08/results/R08S015/originals.sha256').read_text().splitlines())}
    for name in (next(SOURCE.glob('?'*32+'.jsonl')).name,'actual.xml','control/audit.jsonl',TRACE,LOAD):
        check(sha256((SOURCE/name).read_bytes()).hexdigest()==hashes[SOURCE.name+'/'+name],name)
    ev,ops = read(SOURCE)
    check(ev[-1]['kind']=='end' and not ev[-1]['unknown'] and len(ops)==18,'source')
    verify_boxes(SOURCE/'actual.xml','R08Z')
    by = {x['id']:x for x in ev}
    trace = (SOURCE/TRACE).read_bytes().splitlines()
    pins()
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(source=SOURCE.name,model_calls=0,tag=tag,
                       code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()),f)
    b=Body(config('R08Z',paced=True))
    try:
        check((b.run/'actual.xml').read_bytes()==(SOURCE/'actual.xml').read_bytes(),'xml')
        s=Session(b,'conditional')
        try:
            s.source='replay'
            for i,o in enumerate(ops[1:]):
                check(o['receipt']['status']=='segment_finished' and not o['errors'] and not o['error'],'source receipt')
                intent=by[by[o['receipt']['execution']]['decision']]['intent']
                check(intent['name'] in ('move','gripper','lower_until_support'),'source action')
                r=s.actor('prefix-'+str(i),intent['name'],intent['args'])
                print(i,r['status'],s.current()['steps'],flush=True)
                check(not s.unknown and not s.current()['locked'] and r['status']=='motion_completed','stopped')
                check((b.run/TRACE).read_bytes().splitlines()==trace[:o['end']],'trace')
        finally:
            s.close()
    finally:
        b.close()
    return b.run


def score(root):
    def unpack(p):
        with gzip.open(p) as f:
            return f.read()
    legacy=unpack(root/LOAD)
    check(legacy==unpack(SOURCE/LOAD),'19 mismatch')
    result=dict(run=root.name, steps=len((root/TRACE).read_bytes().splitlines()),
                trace_sha256=sha256((root/TRACE).read_bytes()).hexdigest(),
                same_19_sha256=sha256(legacy).hexdigest())
    times=None
    for body,path in [('19',root/LOAD),('21',root/'evaluation/loads-21.jsonl.gz')]:
        rows=list(map(json.loads,unpack(path).splitlines()))
        clock=[(r['solve_s'],r['post_s']) for r in rows]
        check(len(rows)==25*result['steps'] and all(r['target']==body for r in rows),'coverage')
        check(all(b==c for (_,b),(c,_) in zip(clock,clock[1:])), 'gap')
        check(times is None or clock==times,'skew')
        times=clock
        a=np.array([r['solve_z_N'] for r in rows])
        result[body]=dict(samples=len(rows), weight_N=rows[0]['weight_N'],
             max_abs_balance_N=max(abs(r['balance_N']) for r in rows),
             peak_hand_z_N=float(a[:,0].max()),last_hand_table_other_N=a[-1,:3].tolist(),
             hand_without_table_samples=sum(any(c['role']=='hand' and c['force_N'] is not None for c in r['contacts'])
                 and not any(c['role']=='table' and c['force_N'] is not None for c in r['contacts']) for r in rows),
             packed_sha256=sha256(path.read_bytes()).hexdigest())
    return result

if __name__=='__main__':
    print(json.dumps(score(replay(sys.argv[1])),allow_nan=False))
