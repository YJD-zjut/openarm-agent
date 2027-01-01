"""Offline F203. Rehydrate the exact old input before measuring any change."""
import json
from copy import deepcopy
from .gap_audit import records
from .cell_view import project,exact
from .journal import project as ledger
from .desktop import adapt,hashes


def verify(tag):
    h,d,get=records(tag)
    assert h['binding']['workspace'] in ('coder','coder-sealed')
    hist=json.loads(get('history.json'))
    answers=[i for i,m in enumerate(hist) if m['role']=='assistant']
    calls=json.loads(get('events.json'))['calls']
    outputs=[]
    for row in h['history']:
        n=row['turn']
        refs={}
        for c in calls:
            if c['i']>=n:
                continue
            refs[c['id']]=c['result']
            for item in c['result'].get('components',[]):
                refs[item['id']]=item['result']
        wire=json.loads(get(str(n)+'.request.json'))
        before=wire['messages']
        items=hist[:answers[n] if n<len(answers) else len(hist)]
        source=ledger(items,refs)
        old=project(source,refs)
        assert exact(old[1:],before[1:]),(tag,n,'historical reproduction')
        assert before[0]['content'].startswith(old[0]['content'])
        proposal=project(source,refs,mode='receipts')
        after=[before[0],*proposal[1:]]
        assert hashes(before)==hashes(after)
        linked=0
        for a,b in zip(before,after,strict=True):
            if a==b:continue
            assert a['role']==b['role']=='tool'
            k=b['tool_call_id']
            assert a['tool_call_id']==k and k in refs
            view=json.loads(b['content'])
            assert view['full_receipt']==k and view['status']==refs[k]['status']
            for part in view['components']:
                raw=refs[part['id']]
                if not exact(part['result'],raw):
                    assert part['result']['full_receipt']==part['id']
                assert part['result'].get('reason')==raw.get('reason')
                assert part['result'].get('status')==raw.get('status')
            result=view['output']
            if 'result_sources' in result:
                obj=deepcopy(result['result_template'])
                for loc in result['result_sources']:
                    parent=obj
                    for field in loc['path'][:-1]:
                        parent=parent[field]
                    assert parent[loc['path'][-1]] is None
                    parent[loc['path'][-1]]=refs[loc['call_id']]
                    linked+=1
                assert exact(obj,refs[k]['output']['result'])
        baseline=adapt(wire)[1]['expected']
        assert baseline==row['expected']
        if before!=after:
            built,info=adapt(dict(wire,messages=after))
            new=info['expected']
        else:
            new=row['expected']
        outputs.append(dict(turn=n,original=row['expected'],projected=new,images=len(hashes(after)),
                            nested_links=linked))
    return dict(source=d.name,requests=outputs,
        scope='Every original message after the unchanged API contract reproduced. '
              'Image sequence identical. Recount only; no inference, action, or causal claim.')


if __name__=='__main__':
    assert __debug__
    print(json.dumps({k:verify(k) for k in ('189','190')},indent=1))
