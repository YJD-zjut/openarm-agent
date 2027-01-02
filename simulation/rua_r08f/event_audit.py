"""Offline readbacks. Never send a completion or touch an action handler."""
import json
from types import SimpleNamespace
from hashlib import sha256
from rua_r08m.foundation.pilot import Pilot
from .clearance_audit import validate,adapt,enc,session,hashes,records,exact,fact
from .clearance_view import project


def recover(s,key):
    r=Pilot.call(SimpleNamespace(runtime=s),None,'full_receipt',dict(call_id=key),None)
    assert r['historical'] and not r['executed'] and not r['action_snapshot']
    if key in s.issued:assert exact(s.issued[key],r['issued'])
    assert exact(r['receipt'],s.receipts[key])
    return r['receipt']


def check(before,after,ids,s):
    pending=set(ids)
    rows=[]
    for i,(a,b) in enumerate(zip(before,after,strict=True)):
        if a==b:continue
        key=a['tool_call_id']
        pending.remove(key)
        raw=recover(s,key)
        data=json.loads(b['content'])
        if any(x['tool']=='placement_probes' for x in raw['components']):
            seen={}
            validate([a],[b],[key],s,seen)
            for cid,z in seen.items():
                new=next(c['result'] for c in data['components'] if c['id']==cid)
                v=recover(s,cid)
                offsets=[]
                for r,q in zip(v['rows'],new['rows'],strict=True):
                    ref=r['request']
                    if ref['frame']=='base_offset':
                        target=[ref['x_m'],ref['y_m']]
                        assert target==q['requested_base_offset_m']
                        assert q['base_xy_m']==[x+y for x,y in zip(v['base_tcp_m'],target)]
                        offsets.append(target)
                rows.append(dict(index=i,probe=z,offsets=offsets))
            continue
        from .cell_view import display
        shown=json.loads(a['content'])
        assert (exact(raw,shown) or exact(display(key,raw,mode='receipts'),shown)) and data['full_receipt']==key
        for k in ('status','halted','execution_unknown','output'):
            assert exact(shown[k],data[k])
        a1,=raw['components']
        b1,=data['components']
        assert exact(a1,dict(b1,result=a1['result']))
        v=recover(s,a1['id'])
        r=b1['result']
        assert v['status'] in ('stopped','completed') and r['historical'] and r['full_receipt']==a1['id']
        for k in ('status','attempt_id','operation_number','reason','stages','halted','partial',
                  'intent','observation_before','motion_readback','actual_base','surface_tracking','elapsed',
                  'refresh_required','measured_base','wrist_evidence','archived_frames','actual_delta','error'):
            assert exact(v.get(k),r.get(k))
        for k in ('feedback_end','feedback_during'):
            if k in v:assert r[k]['evidence_id']==v[k]['evidence_id']
        rows.append(dict(index=i,operation=r['operation_number'],partial=r['partial'],
                    reason=r.get('reason'),attempt=r['attempt_id'],next_attempt=r['next_attempt'],
                    actual_base=r['actual_base'],stages=r['stages']))
    assert not pending and len(ids)==len(set(ids))
    return rows


def compare(tag):
    h,d,get=records(tag)
    hist=json.loads(get('history.json'))
    out=[]
    effects={}
    for i in range(len(list(d.glob('*.request.json')))):
        raw=get(f'{i}.request.json')
        q=json.loads(raw)
        before=q['messages']
        rec=fact(tag,f'{i}.log')
        assert sha256(enc(q)).hexdigest()==rec['input_sha']
        prefix=hist[:len(before)]
        s=session(prefix)
        messages,ids=project(prefix,before,s.receipts,s.issued,run=d.name)
        if not ids and rec['submitted']:continue
        entries=check(before,messages,ids,s)
        for r in entries:assert effects.setdefault(r['index'],r)==r
        assert hashes(before)==hashes(messages)==rec['image_sha'] and exact(json.loads(raw),q)
        wire,log=adapt(dict(q,messages=messages))
        assert log['image_sha']==rec['image_sha'] and bool(wire)==(log['expected']<32760)
        row=dict(turn=i,submitted=rec['submitted'],original=rec['expected'],alternate=log['expected'],
                 headroom=32760-log['expected'],images=log['images'],changes=[r['index'] for r in entries])
        if not rec['submitted']:
            # Ablate the probe adapter and the archive independently.
            for kind in ('mixed_only','history_only'):
                keep={r['index'] for r in entries if ('probe'in r)==(kind=='mixed_only')}
                other=[x if j in keep else a for j,(a,x) in enumerate(zip(before,messages,strict=True))]
                row[kind]=adapt(dict(q,messages=other))[1]['expected']
        out.append(row)
    return dict(tag=tag,source=d.name,inputs=out,effects=list(effects.values()),
                saved_on_submitted=sum(r['original']-r['alternate'] for r in out if r['submitted']))


if __name__=='__main__':
    assert __debug__
    print(json.dumps(dict(cases=[compare('302'),compare('304')],scope='Frozen inputs. Same images and tools. '
        'Alternate tokens only. No completion, further action or savings inferred.'),indent=1,allow_nan=False))
