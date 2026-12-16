"""Read-only R01 deterministic fixture audit. Exact v1/v2 ledger dialects only."""
import hashlib
import json
import math
from pathlib import Path

REV = 'panda-bound-2'


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def require(ok):
    if not ok:
        raise ValueError('inconsistent evidence')


def verify(history, worker, trace):
    episode = history[0]['id'].split('/')[0]
    for i, row in enumerate(history, 1):
        require(row['id'] == f'{episode}/{i}')
    events = iter(history)
    def take(kind):
        e = next(events)
        require(e['kind'] == kind)
        return e

    version = worker[0]['revision']
    require(version in ('panda-bound-1', REV))
    modern = version == REV
    require(take('start')['policy'] == 'bound-witness')
    obs = take('observation')
    state = take('sample')['state']
    used = set()
    start = 0
    locked = False
    for i, row in enumerate(worker):
        v = row['receipt']
        n = v['steps']
        require(type(n) is int and n >= 0 and row['start'] == start and row['end'] == start+n)
        require(row['width'] == 25 and row['scans'] == 25*n and not row['errors'])
        require(row['revision'] == version and not locked and v['stop_confirmed'] is None)
        require(v['status'] == ('interrupted' if v['first'] else 'segment_finished'))
        if modern:
            scans = row['samples']
            require(len(scans) == 25*n+1)
            nonempty = []
            for j,(step,sub,t,contacts) in enumerate(scans):
                expected = (j//25+1,j%25+1) if j<25*n else (n,26)
                require((step,sub)==expected and abs(t-(start*25+j)*.002)<1e-9)
                if contacts:
                    nonempty.append([[step,sub],[c[:2] for c in contacts]])
            require(nonempty == row['events'])
            if v['first']:
                require(any(s==v['first']['sample'] for s,_ in nonempty))
        if i==0:
            require(v['execution']=='init' and n==10 and not v['first'] and not row['error'])
            start=n
            continue
        decision = take('decision')
        intent = decision['intent']
        call = intent['call_id']
        require(call not in used and decision['observation']==obs['id'])
        used.add(call)
        require(take('decision_time')['decision']==decision['id'])
        auth = take('authorized')
        ex = take('execution')
        dispatch = take('dispatch')
        boundary = take('boundary')
        effect = take('effect')
        exp = take('experience')
        require(auth['before']==state and state['steps']==start and intent['state_id']==state['id'])
        require(all(r['decision']==decision['id'] for r in (auth,ex,exp)))
        require(ex['expected_op']==i-1 and ex['observation']==obs['id']==exp['observation'])
        proof=boundary['proof']
        require(all(r['execution']==ex['id'] for r in (dispatch,boundary,effect,exp,v,proof)))
        require(proof['revision']==version and proof['steps']==n and proof['status']==v['status'])
        require(proof['first']==(v['first'] or {}).get('reason') and proof['stop_confirmed'] is None)
        target=auth['target']
        cmd=dispatch['cmd']
        args=intent['args']
        if intent['name']=='move':
            require(args['frame']==target['frame']=='world' and target['state_id']==state['id'])
            require(args['xyz_m']==target['xyz'] and target['snapshot_id'] is None)
            half=args['yaw_world_rad']/2
            q=[math.cos(half),math.sin(half),0,0]
            # Same unit rotation, two signs. Keep exact wire hashes below.
            # Absolute 1e-12 covers trig rounding (incl. cos(pi/2)), not servo error.
            actual=target['quat']
            require(len(actual)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in actual))
            require(abs(math.hypot(*actual)-1)<1e-12)
            require(any(all(abs(a-sign*b)<1e-12 for a,b in zip(q,actual)) for sign in (1,-1)))
            expected=dict(xyz=target['xyz'],quat=target['quat'])
        else:
            require(intent['name']=='gripper')
            expected=dict(grip={'close':1,'open':-1}[args['command']])
            require(digest(expected)==digest(target))
        require(digest(cmd)==digest(expected))
        if modern:
            require(row['cmd']==cmd and proof['command_hash']==digest(cmd))
            require(proof['audit_hash']==digest(row))
        result=effect['result']
        start+=n
        locked=bool(row['error'] or v['first'])
        require(result['steps']==start and exp['operation']==result['operation_number']==i)
        require(result['status']==exp['status']==('interrupted' if locked else 'motion_completed'))
        require(result['reason']==(row['error'] or ('contact_latch' if v['first'] else '')))
        require(exp['receipt_hash']==digest(result))
        obs=take('observation')
        receipt=take('receipt')
        require(receipt['call_id']==call)
        state=receipt['result']['body']
        require(state['steps']==obs['steps']==start and state['locked'] is locked)
        require(receipt['result']==dict(result,body=state))
        if modern:
            require(result['execution']==ex['id'] and result['revision']==version)
        elif 'execution' in result or 'revision' in result:
            raise ValueError('mixed version')
    if locked:
        retry=take('decision')
        require(take('decision_time')['decision']==retry['id'])
        refused=take('refused')
        require(refused['decision']==retry['id'] and refused['reason']=='locked')
        ack=take('receipt')
        require(ack['call_id']==retry['intent']['call_id'] and ack['call_id'] not in used)
        require(ack['result']==dict(status='not_started',reason='locked'))
    end=take('end')
    require(end['locked'] is locked and end['unknown'] is False and next(events,None) is None)
    require(len(worker)>1 and len(trace)==start and all(t['step']==i for i,t in enumerate(trace,1)))
    return 'matched_v2_records_only' if modern else 'matched_legacy_implicit_id'


def load(folder):
    paths=list(folder.glob('*.jsonl'))
    require(len(paths)==1)
    return [list(map(json.loads,p.read_text().splitlines())) for p in
            (paths[0],folder/'evaluation/boundary.jsonl',folder/'evaluation/trace.jsonl')]


def reconcile(folder):
    try:
        return verify(*load(folder))
    except (OSError,ValueError,TypeError,KeyError,IndexError,OverflowError,StopIteration,AttributeError):
        return 'unknown'


if __name__=='__main__':
    import sys
    for path in sys.argv[1:]:
        print(path,reconcile(Path(path)))
