"""Offline R01 ledger adapter. No control, reward, or model input authority."""
import hashlib
import json
from pathlib import Path
from r01_reconcile import digest, require

BASE = '527fc4072a79df1295fe52aed6badcb39e129498'
VERSION = 'r02/0.1'


def project(events, execution):
    """One confirmed movement. Missing downstream delivery remains unknown."""
    index = {r['id']: r for r in events}
    session = execution.split('/')[0]
    require(len(index) == len(events))
    require(all(k.startswith(session + '/') for k in index))

    def one(kind, **refs):
        rows = [r for r in events if r['kind'] == kind and
                all(r.get(k) == v for k, v in refs.items())]
        require(len(rows) == 1)
        return rows[0]

    x = one('execution', id=execution)
    d = one('decision', id=x['decision'])
    o = one('observation', id=d['observation'])
    a = one('authorized', decision=d['id'])
    p = one('dispatch', execution=execution)
    b = one('boundary', execution=execution)
    e = one('effect', execution=execution)
    t = one('experience', execution=execution)
    cid = d['intent']['call_id']
    r = one('receipt', call_id=cid)
    seq = [events.index(i) for i in (o,d,a,x,p,b,e,t,r)]
    require(seq == sorted(seq))
    require(o['id'] == x['observation'] == t['observation'])
    require(t['decision'] == d['id'] and a['before']['id'] == d['intent']['state_id'])
    require(b['proof']['command_hash'] == digest(p['cmd']))
    effect = e['result']
    require(effect['execution'] == execution and digest(effect) == t['receipt_hash'])
    require(effect['status'] == t['status'] == 'motion_completed')
    require(effect['operation_number'] == t['operation'] == o['operation']+1)
    require(effect['steps'] == o['steps'] + effect['actual_steps'])
    require(all(r['result'].get(k) == v for k,v in effect.items()))
    delivered = next((v for v in events[seq[-1]+1:] if v['kind']=='delivery'
                      and v['accepted_response'] is True and cid in v['receipt_ids']), None)
    return dict(version=VERSION, session=session, observation=o['id'], snapshot=o['snapshot'],
                decision=d['id'], source=d['source'], authorization=a['id'], execution=execution,
                boundary=b['id'], effect=e['id'], experience=t['id'], receipt=r['id'],
                feedback_wire=delivered['wire'] if delivered else None,
                end_sim_s=e['sim_time'], steps=effect['actual_steps'], status=t['status'],
                task_success=None, learning_eligibility=None)


def extract(root):
    root = Path(root)
    log, = root.glob('????????????????????????????????.jsonl')
    events = list(map(json.loads, log.read_bytes().splitlines()))[14:33]
    sha = lambda f: hashlib.sha256(f.read_bytes()).hexdigest()
    hashes = {f.name: sha(f) for f in (log, root/'3.wire', root/'4.wire',
                                       root/'3.response', root/'4.response')}
    for turn in (3,4):
        wire = hashes[f'{turn}.wire']
        require(any(v['kind']=='preflight' and v['turn']==turn and v['wire']==wire for v in events))
    ref = project(events, log.stem+'/25')
    require(ref['feedback_wire']==hashes['4.wire'])
    return dict(adapter_base=BASE, archive=root.name, hashes=hashes, events=events, reference=ref)
