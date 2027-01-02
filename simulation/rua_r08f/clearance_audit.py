"""F283. Previously logged context only. No inference, state reader or simulation."""
import json
from hashlib import sha256
from types import SimpleNamespace
from rua_r08m.foundation.pilot import Pilot
from .area_probe import fact
from .clearance_view import project
from .cell_view import exact
from .desktop import adapt,enc,hashes
from harness01.context import compact as transport
from .gap_audit import records
from .task_window_probe import session


def validate(before,after,ids,s,seen):
    pending=list(ids)
    for m,v in zip(before,after,strict=True):
        if m==v:continue
        key=pending.pop(0)
        assert m['role']==v['role']=='tool' and key==v['tool_call_id']==m['tool_call_id']
        raw=json.loads(m['content'])
        alt=json.loads(v['content'])
        assert exact(dict(alt,components=raw['components']),raw)
        reply=Pilot.call(SimpleNamespace(runtime=s),None,'full_receipt',{'call_id':key},None)
        assert (reply['historical'] and not reply['executed'] and not reply['action_snapshot']
                and exact(reply['receipt'],s.receipts[key]) and exact(reply['issued'],s.issued[key]))
        for old,new in zip(raw['components'],alt['components'],strict=True):
            if old==new:continue
            cid=new['id']
            assert new['tool']=='placement_probes' and exact(dict(new,result=old['result']),old)
            ref=Pilot.call(SimpleNamespace(runtime=s),None,'full_receipt',{'call_id':cid},None)
            u=old['result']
            r=new['result']
            assert (exact(ref['receipt'],u) and ref['historical'] and not ref['executed']
                    and r['full_receipt']==cid)
            for k in set(u)-{'rows','body_only_samples'}:assert exact(u[k],r[k])
            for k,b in u.get('body_only_samples',{}).items():assert exact(b,r['body_only_samples'][k])
            for a,b in zip(u['rows'],r['rows'],strict=True):
                assert (exact(a['base_xy_m'],b['base_xy_m']) and a['nominal_clear'] is b['nominal_clear']
                        and b['edge_xy_mm']==[round(x*1000,1) for x in a['table_center_margins_m']])
                full=[dict(r['checks'][i],yaw_delta_deg=y) for y,i in b['yaw_deg_check_index0']]
                assert full==a['checks']
                assert (b['visible_mm'] is None)==(r['visible_source']['visible']=='unknown')
            entry=dict(parent=key,child=cid,snapshot=r['snapshot_id'],operation=r['operation_number'],
                view=r['visible_source'],body_only=r.get('body_only_samples'),
                points=[{k:b[k] for k in ('base_xy_m','nominal_clear','visible_mm','edge_xy_mm')}
                        for b in r['rows']],yaw_checks=sum(len(x['checks']) for x in u['rows']))
            assert seen.setdefault(cid,entry)==entry
    assert not pending


def compare(tag):
    h,d,get=records(tag)
    hist=json.loads(get('history.json'))
    runs=[]
    examples={}
    for i in range(len(list(d.glob('*.request.json')))):
        raw=get(f'{i}.request.json')
        q=json.loads(raw)
        before=q['messages']
        rec=fact(tag,f'{i}.log')
        assert sha256(enc(q)).hexdigest()==rec['input_sha']
        prefix=hist[:len(before)]
        s=session(prefix)
        after,ids=project(prefix,before,s.receipts,s.issued)
        validate(before,after,ids,s,examples)
        assert exact(json.loads(raw),q)
        assert hashes(before)==hashes(after)==rec['image_sha']
        if not ids:continue
        assert rec['submitted']
        old=fact(tag,f'{i}.wire')
        assert old['messages']==transport(q)['messages'] and rec['expected']==32760-old['max_tokens']
        wire,log=adapt(dict(q,messages=after))
        assert wire and hashes(wire['messages'])==rec['image_sha']
        runs.append(dict(turn=i,original_tokens=rec['expected'],proposed_tokens=log['expected'],
                    parents=ids,images=len(rec['image_sha'])))
    return dict(tag=tag,run=h['run'],old_actor_prompt_tokens=h['cost']['actor_prompt_tokens'],
        deltas=runs,examples=list(examples.values()),
        saved=sum(x['original_tokens']-x['proposed_tokens'] for x in runs))


if __name__=='__main__':
    assert __debug__
    print(json.dumps(dict(inputs=[compare(t) for t in ('240','278','281','292')],
        scope='Only exact delivered read-only probe receipts. Same input except presentation. '
              'No claim about the next decision, cache, wall time or usability.'),indent=1,allow_nan=False))
