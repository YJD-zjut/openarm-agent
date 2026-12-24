"""Offline independent review. Input is management/research/r05_monitor/M05-POST18."""
from collections import Counter
import hashlib, io, json, sys, tarfile
from pathlib import Path
import numpy as np


def review(root):
    pack = root / 'raw.tar.xz'
    digest = hashlib.sha256(pack.read_bytes()).hexdigest()
    assert digest == '357c10c62f01916381b95efb0cb2dc141f830379b25d0070d228d43c1c8a34e2'
    sha = {k:(h,int(n)) for h,n,k in (l.split('\t') for l in (root/'index.tsv').read_text().splitlines())}
    data = {}
    with tarfile.open(pack) as t:
        for m in t:
            if m.isfile():
                k=Path(m.name).name
                assert k not in data
                b=t.extractfile(m).read()
                assert sha[k]==(hashlib.sha256(b).hexdigest(),len(b))
                data[k]=b
    read=lambda k: json.loads(data[k+'.json'])
    ev=read('events')
    audit=json.loads((root/'audit.json').read_bytes())
    hist=read('history')
    assert len(ev['requests'])==len(audit['requests'])==23 and ev['termination']=='stop'
    total=0
    seen=set()
    actions=[]
    for i, row in enumerate(audit['requests']):
        req=read(f'{i}.request')
        resp=read(f'{i}.response')
        msgs=req['messages']
        assert msgs==hist[:len(msgs)]
        reply=resp['choices'][0]['message']
        assert reply==hist[len(msgs)]
        assert resp['delivery']=='reply_received' and row['phase']=='completed'
        rid=resp['client_request_id']
        assert rid==row['request_id'] and rid not in seen
        seen.add(rid)
        assert row['usage']==resp['usage']==ev['requests'][i]['usage']
        total+=resp['usage']['total_tokens']
        assert 'check_placement' in [t['function']['name'] for t in req['tools']]
        if i==22:
            assert not reply.get('tool_calls') and resp['choices'][0]['finish_reason']=='stop'
            continue
        call,=reply['tool_calls']
        receipt=hist[len(msgs)+1]
        c=ev['calls'][i]
        assert c['i']==i and c['id']==receipt['tool_call_id']==call['id']
        assert json.loads(receipt['content'])==c['result'] and c['tool']==call['function']['name']
        actions.append(c['tool'])
    assert len(actions)==22 and 'check_placement' not in actions
    ops=read('operations')
    checks=[]
    for n,i in enumerate([7,10,14,19],1):
        r=ev['calls'][i]['result']
        op=ops[n-1]
        assert op['operation_number']==r['operation_number']==n and op['attempt_id']==r['attempt_id']
        assert op['status']==r['status']
        if n in (2,3):
            actual=Counter(v['result'] for v in read('transport-'+str(n)))
            assert actual==r['transport_search']['first_failed_check_counts']
            assert r['transport_search']['global_feasibility'] is None
            assert not r['transport_search'].get('first_predicted_pairs')
            checks.append([i,r['intent'],actual])
    assert ev['calls'][11]['result']['error']=='operation_identity'
    assert ev['calls'][12]['result']['error']=='stale_snapshot'
    assert ev['calls'][19]['result']['reason']=='release_interlock'
    contacts=read('contacts')
    with np.load(io.BytesIO(data['physics.npz']),allow_pickle=False) as d:
        t=d['time']
        assert len(t)==len(contacts) and np.all(np.diff(t)>0)
        end=np.searchsorted(t,ev['sim_s'],side='right')
        addr=read('layout')['block0']
        xyz=d['qpos'][:end,addr:addr+3]
    pads={'openarm_right_'+side+'_finger_collision' for side in ('left','right')}
    peers=[{v for pair in row if 'block0' in pair for v in pair} for row in contacts[:end]]
    held=[i for i,x in enumerate(peers) if pads<=x and 'front_table' not in x]
    assert held[-1]==end-1
    baseline=json.loads((root.parent/'M04-B01A/audit.json').read_bytes())
    counter=json.loads((root.parent/'M04-B01G/audit.json').read_bytes())
    pdir=root.parents[1]/'r06_monitor/M02-R06P01'
    assert json.loads((pdir/'request').read_bytes())['source']=='5ccaddbf774549f2425e1973d39ec7251ca46ca9'
    p=json.loads((pdir/'probes.json').read_bytes())
    assert p['executed'] is False and p['dispatch_authorization'] is None
    assert p['sim_s']==baseline['sim_s']==ev['sim_s']
    assert p['base_tcp_m']==[r[3] for r in baseline['actual_tcp'][:3]]
    snapshots=[]
    for k in sorted(data):
        if not k.endswith('.body.json'):continue
        m=read(k[:-5])['measurement']
        if m['time_s']!=p['sim_s']:continue
        assert m['state_id']==k[:-10] and m['tcp_m']==p['base_tcp_m']
        assert len(m['joints']['position'])==18 and m['joints']['position']==baseline['qpos'][:18]
        snapshots.append(m['state_id'])
    assert len(snapshots)==3
    rows=p['rows']
    assert [r['nominal_clear'] for r in rows]==[False]*4+[True]*2
    for row in rows:
        q=row['request']
        xy=np.array([q['x_m'],q['y_m']])
        if q['frame']=='base_offset':xy+=p['base_tcp_m'][:2]
        else: assert q['frame']=='base_xy'
        assert xy.tolist()==row['base_xy_m']
    assert rows[-1]['base_xy_m']==rows[-2]['base_xy_m'] and rows[-1]['checks']==rows[-2]['checks']
    for n,turn in ((2,11),(3,15)):
        orig,=[r for r in counter if r['turn']==turn and r['original_log']]
        log=read('transport-'+str(n))
        assert orig['xy']==rows[n]['base_xy_m'] and orig['log']==log
        assert [{k:c[k] for k in ('yaw_delta_deg','result')} for c in rows[n]['checks']]==log
    pairs=[c['first_predicted_pair'] for c in rows[3]['checks'] if 'first_predicted_pair' in c]
    assert len(pairs)==4
    return dict(equal_robot_snapshots=snapshots,probe_pairs=pairs,probe_alias=rows[-1]['base_xy_m'],pack=digest,verified=len(data),manifest=len(sha),missing=sorted(sha.keys()-data.keys()),
                tokens=total,wall_s=ev['wall_s'],end_s=ev['sim_s'],last_sample_s=t[end-1],
                excluded=int(len(t)-end),bilateral_off_table=len(held),rise_mm=1000*(xyz[held,2].max()-xyz[40,2]),
                xy_mm=1000*np.linalg.norm((xyz[-1]-xyz[40])[:2]),end_contacts=sorted(peers[-1]),
                stages=[s['label'] for s in read('stages') if 'actual_tcp' in s],
                calls=actions,placement=checks,termination=ev['termination'])
if __name__=='__main__':
    print(json.dumps(review(Path(sys.argv[1])),indent=2))
