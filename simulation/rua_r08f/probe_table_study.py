"""F372. Frozen local tokenizer comparison; no model call or physical replay."""
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import json,os
from rua_r08m.foundation.pilot import Pilot
from .area_probe import fact
from .cell_view import project as cells,exact
from .clearance_view import project as probes
from .desktop import enc,adapt,hashes
from .gap_audit import records
from .journal import project as journal
from .probe_table import compress
from .task_window import project as task
from .task_window_probe import session
from .vision_window import VisionWindow


def original(src,run,linked,*,row_errors):
    s=session(src)
    base=cells(journal(src,s.receipts),s.receipts,mode='receipts')
    shown,_=task(src,base,s.receipts,s.issued)
    verified=[]
    prior,_=probes(src,shown,s.receipts,s.issued,run=run,measured=True,rolling=True,
                   linked=linked,row_errors=row_errors,verified=verified)
    return s,prior,verified


def check(s,before,after,ids):
    assert len(before)==len(after)
    used=[]
    n=0
    for a,b in zip(before,after,strict=True):
        if exact(a,b):continue
        assert a['role']==b['role']=='tool'
        k=b['tool_call_id']
        used.append(k)
        left,right=(json.loads(v['content'])for v in (a,b))
        assert a['tool_call_id']==right['full_receipt']==k
        assert exact(left['output'],right['output'])
        def recall(key):
            v=Pilot.call(SimpleNamespace(runtime=s),None,'full_receipt',{'call_id':key},None)
            assert v['executed'] is False and v['action_snapshot'] is False and v['historical']
            assert exact(v['receipt'],s.receipts[key])
            return v['receipt']
        root=recall(k)
        for x,y,full in zip(left['components'],right['components'],root['components'],strict=True):
            assert x['id']==y['id']==full['id'] and x['tool']==y['tool']==full['tool']
            r,t=x['result'],y['result']
            if exact(r,t):continue
            n+=1
            assert t['full_receipt']==y['id'] and exact(recall(y['id']),full['result'])
            for field in ('snapshot_id','attempt_id','operation_number','error','status','reason','halted',
                          'partial','executed','execution_unknown','intent','landing_observation',
                          'actual_base','actual_delta','scene_changes','surfaces','stages'):
                if field in r:assert exact(r[field],t[field]),field
            if x['tool']=='placement_probes':
                for old,new in zip(r['rows'],t['rows'],strict=True):
                    if exact(old,new) and 'error' in old:continue
                    assert exact({k:v for k,v in old.items()if k!='yaw_deg_check_index0'},
                                 {k:v for k,v in new.items()if k!='yaw_deg_check_index0'})
                    for (a0,i),(b0,j) in zip(old['yaw_deg_check_index0'],new['yaw_deg_check_index0'],strict=True):
                        item=r['checks'][i]
                        assert a0==b0 and t['checks'][j]==[item['result'],*item.get('first_predicted_pair',[])[:2]]
    assert len(used)==len(ids) and set(used)==set(ids)
    return n


def study(tag,*,current=False):
    h,d,get=records(tag)
    hist=json.loads(get('history.json'))
    linked=h['binding']['history']=='linked_window'
    limit=VisionWindow().manager.max_prompt_tokens
    trace={z['turn']:z for z in map(json.loads,get('runtime.jsonl').splitlines())
           if z['event']=='clearance_view'}
    rows=[]
    for t in range(len(list(d.glob('*.request.json')))):
        q=fact(tag,f'{t}.request.json')
        log=fact(tag,f'{t}.log')
        assert sha256(enc(q)).hexdigest()==log['input_sha']
        src=hist[:len(q['messages'])]
        size=log['expected']
        row=dict(turn=t,original=size,submitted=log['submitted'],count=size,edits=0)
        rows.append(row)
        if size<=limit or t not in trace:continue
        s,before,verified=original(src,d.name,linked,row_errors=trace[t].get('row_errors',False))
        assert len(before)==len(q['messages']) and all(x==y for x,y in zip(before,q['messages'])
            if x['role'] in ('assistant','tool'))
        shown=q['messages']
        if current:
            s,new,verified=original(src,d.name,True,row_errors=True)
            shown=[x if x['role']=='tool' else y for x,y in zip(new,shown,strict=True)]
            row['linked']=adapt(dict(q,messages=shown))[1]['expected']
        after,ids=compress(d.name,verified,shown) if row.get('linked',size)>limit else (shown,[])
        changed=check(s,shown,after,ids)
        assert hashes(after)==hashes(q['messages'])==log['image_sha']
        assert adapt(q)[1]['expected']==size
        alt=dict(q,messages=after)
        count=adapt(alt)[1]['expected']
        assert sha256(enc(q)).hexdigest()==log['input_sha']
        row.update(edits=changed,count=count,parents=ids,draft_sha=sha256(enc(alt)).hexdigest())
    return dict(tag=tag,run=d.name,rows=rows)


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name in ('R08OF372','R08OF373')
    runs=[]
    for tag in ('370','371','337','330','351','352','357','358'):
        r=study(tag,current=job.name=='R08OF373')
        (job/(tag+'.json')).write_text(json.dumps(r,allow_nan=False))
        runs.append(r)
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),runs=runs,
        model_calls=0,scope='Existing local token accounting on sealed histories. No generation '
                           'or replay. A shorter input says nothing about the next action.'),
        allow_nan=False,indent=1))
