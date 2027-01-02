"""F280. Sealed input deltas at the real local tokenizer. No model or motions."""
import json
from types import SimpleNamespace
from rua_r08m.foundation.pilot import Pilot
from .area_probe import fact
from .cell_view import exact
from .desktop import adapt,hashes
from .gap_audit import records
from .task_window import boundary,project


def session(hist):
    receipts={}
    issued={}
    for m in hist:
        for c in m.get('tool_calls') or ():
            issued[c['id']]=dict(tool=c['function']['name'],
                                 arguments=json.loads(c['function']['arguments']))
        if m['role']=='tool':
            r=json.loads(m['content'])
            receipts[m['tool_call_id']]=r
            for c in r.get('components',[]):
                assert c['id'] not in receipts
                receipts[c['id']]=c['result']
    return SimpleNamespace(receipts=receipts,issued=issued)


def check(hist,before,after,changed,s):
    cut=boundary(hist)
    pending=list(changed)
    for j,(a,b) in enumerate(zip(before,after,strict=True)):
        if a==b:
            continue
        assert j<cut and a['role']==b['role']=='tool'
        k=pending.pop(0)
        assert k==b['tool_call_id']==a['tool_call_id']
        old=Pilot.call(SimpleNamespace(runtime=s),None,'full_receipt',{'call_id':k},None)
        assert not old['executed'] and not old['action_snapshot'] and old['historical']
        assert exact(old['issued'],s.issued[k])
        assert exact(old['receipt'],json.loads(hist[j]['content']))
        v=json.loads(b['content'])
        assert v['historical'] and v['full_receipt']==k
        assert v['status']==old['receipt']['status']=='program_returned'
        for c,row in zip(old['receipt']['components'],v['calls'],strict=True):
            r=c['result']
            assert c['tool']==row['tool']
            for f in ('snapshot_id','attempt_id','operation_number','status'):
                assert r.get(f)==row.get(f)
            if r.get('motion_readback'):
                m=r['motion_readback']
                assert row['motion_readback']['slider_mm']==m['observed_end']['slider_mm']
                assert row['motion_readback']['delta_base_mm']==m['delta_base_mm']
    assert not pending


def compare(tag):
    h,root,get=records(tag)
    hist=json.loads(get('history.json'))
    rows=[]
    for i in range(len(list(root.glob('*.request.json')))):
        original=fact(tag,f'{i}.log')
        q=json.loads(get(f'{i}.request.json'))
        before=q['messages']
        active=hist[:len(before)]
        s=session(active)
        after,ids=project(active,before,s.receipts,s.issued)
        check(active,before,after,ids,s)
        assert hashes(before)==hashes(after)==original['image_sha']
        assert before==json.loads(get(f'{i}.request.json'))['messages']
        if ids:
            wire,log=adapt(dict(q,messages=after))
            count=log['expected']
            assert bool(wire)==(count<32760) and original['expected']>count
        else:
            assert not boundary(active)
            count=original['expected']
        rows.append(dict(turn=i,prior_boundary=boundary(active),original_tokens=original['expected'],
                         original_submitted=original['submitted'],tokens=count,
                         space=32760-count,verified_via_full_receipt=ids))
    return dict(job=h['job'],run=root.name,requests=rows,
                scope='Same input and image sets as delivered or counted. No new outputs, KV or success estimate.')


if __name__=='__main__':
    assert __debug__
    print(json.dumps(compare('278'),indent=1))
