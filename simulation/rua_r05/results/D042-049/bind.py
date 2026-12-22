"""Reconcile exact requested targets with receipts; evaluate no new trajectories."""
from pathlib import Path
import json,sys
from rua_r05.signal_history import one, check
from rua_r05.matched_watch import COMPLETE_CASES
from hashlib import sha256
import numpy as np
base=Path(sys.argv[1])
source=json.loads(Path(__file__).with_name('results.json').read_bytes())
check([z['tag'] for z in source]==list(COMPLETE_CASES),'order')
for z in source:
    tag=z['tag']
    meta=json.loads((base/('g-attempt-'+tag)).read_bytes())
    check((meta['condition'],meta['mode'])==COMPLETE_CASES[tag] and meta['code'].startswith('3ed8cc67'),'freeze')
    root=base/z['run']
    def read(p):
        raw=(root/p).read_bytes()
        check(sha256(raw).hexdigest()==z['hashes'][p],p)
        return list(map(json.loads,raw.splitlines()))
    events=read(one(root.glob('?'*32+'.jsonl')).name)
    ctl=read('control/audit.jsonl')
    if not z['transfer']:
        print(tag,'no transfer')
        continue
    origin=np.array(one(e for e in events if e['kind']=='transport')['reference']['eef'])
    cmds=[]
    for r in z['requests']:
        if not r['consumed'] or r['consumed']['action'] not in ('watch','shift'):continue
        cid,name,args=r['call']
        c=one(v for v in z['physical_calls'] if v['call_id']==cid)
        u=one(v for v in ctl if v['receipt']['execution']==c['execution'])
        target=origin+np.array(args.get('delta_m',args.get('total_offset_from_lift_m')))
        check(name=='shift_world' and np.array_equal(target,u['cmd']['xyz']),'lift reference')
        cmds.append((r['epoch'],round(1000*(target[0]-origin[0]),3),u['start'],u['end'],c['status']))
    t=next((r['relative_to_end_ms'] for r in z['requests'] if r['consumed'] and r['consumed']['stage']=='consume_revision'),{})
    print(tag,meta['mode'],meta['condition'],cmds,'relative ms', {k:round(v,1) for k,v in t.items() if v is not None},'actual',*[round(z[k][0],3) for k in ('first_mm','final_mm')],z['not_free_opposed_samples'],z['calls'],z['root_tokens'],z['control_steps'])
