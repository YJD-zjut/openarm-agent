"""S013 native hold intervals. Offline only. Read no future data."""
from pathlib import Path
from hashlib import sha256
from math import dist
import json,sys
from rua_r05.signal_history import check,one
from r01_a11_score import SIDE
from r01_reconcile import digest

root=Path(sys.argv[1])
hashes={}
def prefix(file,last):
    digest=sha256()
    rows=[]
    with file.open('rb') as f:
        for line in f:
            digest.update(line)
            e=json.loads(line)
            rows.append(e)
            if last(e):
                hashes[file.name]=digest.hexdigest()
                return rows
    raise ValueError('missing boundary')
es=prefix(one(root.glob('?'*32+'.jsonl')),lambda e:e['kind']=='charge' and e['turn']==156)
pre={e['turn']:e for e in es if e['kind']=='preflight'}
def load(n,kind):
    name=f'{n}.{kind}'
    raw=(root/name).read_bytes()
    hashes[name]=sha256(raw).hexdigest()
    if kind=='wire':check(hashes[name]==pre[n]['wire'],'input integrity')
    return json.loads(raw)

def records(n):
    phase=es[es.index(pre[n]):es.index(pre[n+1])]
    def get(k):return one(e for e in phase if e['kind']==k)
    call=one(one(load(n,'response')['choices'])['message']['tool_calls'])
    args=json.loads(call['function']['arguments'])
    dec=get('decision')
    check(dec['source']=='self' and dec['intent']['call_id']==call['id'] and
          dec['intent']['args']==args and call['function']['name']==dec['intent']['name']=='maintain_pose','intent')
    auth=get('authorized')
    before=auth['before']
    ex=get('execution')
    check(auth['decision']==ex['decision']==dec['id'] and before['id']==dec['intent']['state_id'],'authorization')
    cmd=get('dispatch')
    check(cmd['execution']==ex['id'] and cmd['cmd']==dict(xyz=before['eef'],quat=before['quat'],hold_steps=args['steps']),'dispatch')
    receipt=get('receipt')
    v=receipt['result']
    check(receipt['call_id']==call['id'] and v['execution']==ex['id'] and v['status']=='motion_completed','receipt')
    check(json.loads(one(m['content'] for m in load(n+1,'wire')['messages'] if m.get('tool_call_id')==call['id']))==v,'delivery')
    check(one(e for e in es if e['kind']=='charge' and e['turn']==n+1)['status']==200,'next response')
    proof=get('boundary')['proof']
    check(proof['execution']==ex['id'] and proof['status']=='segment_finished' and proof['stop_confirmed'] is None and proof['first'] is None and
          proof['steps']==args['steps'],'boundary')
    audit=prefix(root/'control/audit.jsonl',lambda row: row['receipt']['execution']==ex['id'])[-1]
    check(digest(audit)==proof['audit_hash'] and digest(cmd['cmd'])==proof['command_hash'] and
          cmd['cmd']==audit['cmd'] and not audit['error'] and not audit['errors'],'audit')
    glossary='These fields do not establish identity, load sharing, clearance or continued retention.'
    check(glossary in load(n+1,'wire')['messages'][0]['content'],'actual contact glossary')
    pf=v['physical_feedback']
    check(pf['start_s']==before['time'] and pf['end_s']==v['body']['time'] and
          pf['actual_steps']==args['steps']==v['body']['steps']-before['steps'],'time')
    return dict(turn=n,execution=ex['id'],before=before['id'],after=v['body']['id'],
        audit_hash=proof['audit_hash'],steps=args['steps'],start_s=pf['start_s'],end_s=pf['end_s'],
        native_contact=v['body']['contact_checks'],native_settled=pf['settled'],
        native_load=pf['load_transfer'],native_force=pf['force_N'],
        measured_eef_change_mm=1000*dist(before['eef'],v['body']['eef']),
        root_request_to_charge_s=(get('charge')['wall_ns']-pre[n]['wall_ns'])/1e9)
holds=[records(n) for n in (133,155)]
a,b=holds
check(a['after']==b['before'] and a['end_s']==b['start_s'],'two contiguous intervals')
rows=prefix(root/'evaluation/a11.jsonl',lambda e:e['key'][0]==b['execution'] and e['terminal'])
def target(r):return r['objects']['21']
def stats(rs):
    ts=[r['time'] for r in rs]
    check(ts==sorted(ts),'time order')
    def opposed(r):return {SIDE[g] for g,x,ok in r['fingers'] if x==21 and ok}=={0,1}
    return dict(seconds=ts[-1]-ts[0],samples=len(ts),timestamps=len(set(ts)),
        finger_control_targets=len({tuple(r['ctrl']) for r in rs}),
        error_count=sum(bool(r['error']) for r in rs),
        actions=sorted({r['action'] for r in rs}),
        largest_dt_s=max(t-u for t,u in zip(ts[1:],ts)),
        nonopposed=sum(not opposed(r) for r in rs),support_samples=sum(bool(target(r)['links']) for r in rs),
        minimum_clearance_mm=min(target(r)['clearance'] for r in rs)*1000,
        max_center_from_start_mm=max(dist(target(rs[0])['xyz'],target(r)['xyz']) for r in rs)*1000,
        max_hand_relative_center_from_start_mm=max(dist(target(rs[0])['rel'],target(r)['rel']) for r in rs)*1000,
        hand_relative_end_change_mm=dist(target(rs[0])['rel'],target(rs[-1])['rel'])*1000)
all_rows=[]
for h in holds:
    samples=[r for r in rows if r['key'][0]==h['execution']]
    check(samples[0]['time']==h['start_s'] and samples[-1]['time']==h['end_s'] and samples[-1]['terminal'],'physical coverage')
    h['physical']=stats(samples)
    all_rows+=samples
check([e['id'] for e in es[es.index(pre[133]):] if e['kind']=='execution']==[a['execution'],b['execution']],'extra motion')
print(json.dumps(dict(holds=holds,combined=stats(all_rows),hashes=hashes,
    scope='Body 21 in S013. Center evolution is not a measurement of interfacial slip. Time spent reasoning adds no simulated hold.'),indent=2))
