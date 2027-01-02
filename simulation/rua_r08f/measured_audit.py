"""F320. Fixed historical actor inputs. No execution or completion request."""
import os,json
from pathlib import Path
from hashlib import sha256
from .task_window_probe import session,exact,hashes,fact,records,adapt
from .desktop import enc
from .arm_cell_audit import verify_views
from .event_audit import recover
from .journal import project as journal
from .cell_view import project as cells
from .task_window import project as tasks
from .clearance_view import project
from .event_window import measured_stop


def recompute(tag):
    h,d,get=records(tag)
    hist=json.loads(get('history.json'))
    assert h['binding']['history']=='event_window'
    total=len(list(d.glob('*.request.json')))
    rows=[]
    for i in range(total):
        q=fact(tag,str(i)+'.request.json')
        rec=fact(tag,str(i)+'.log')
        assert rec['input_sha']==sha256(enc(q)).hexdigest()
        before=q['messages']
        source=hist[:len(before)]
        s=session(source)
        base=cells(journal(source,s.receipts),s.receipts,mode='receipts')
        start,ids=tasks(source,base,s.receipts,s.issued)
        original,indices=project(source,start,s.receipts,s.issued,run=d.name)
        verify_views(source,before,d.name,ids,indices)
        variant,updated=project(source,start,s.receipts,s.issued,run=d.name,measured=True)
        if variant==original:continue
        after=list(before)
        changes=[]
        for j,(a,b) in enumerate(zip(original,variant,strict=True)):
            if a==b:continue
            assert before[j]==a and a['role']==b['role']=='tool'
            key=b['tool_call_id']
            assert key==a['tool_call_id'] and key in updated
            r=recover(s,key)
            assert not measured_stop(d.name,r)
            o,v=json.loads(a['content']),json.loads(b['content'])
            assert v['full_receipt']==key and v['status']==r['status']
            assert exact(o['output'],v['output'])
            detail=[]
            for old,prior,new in zip(r['components'],o['components'],v['components'],strict=True):
                if prior==new:continue
                c=new['id']
                assert c==old['id']==prior['id'] and old['tool']==new['tool']
                src=recover(s,c)
                assert exact(src,old['result'])
                brief=new['result']
                assert brief['full_receipt']==c and brief['historical']
                for k in ('snapshot_id','intent','stages','operation_number','attempt_id','status',
                          'actual_base','partial','reason','halted','support_map','body_only_samples'):
                    assert exact(brief.get(k),src.get(k)),k
                detail.append(dict(tool=old['tool'],id=c,operation=src.get('operation_number')))
            changes.append(dict(index=j,key=key,children=detail))
            after[j]=b
        verify_views(source,after,d.name,ids,updated,measured=True)
        assert hashes(before)==hashes(after)==rec['image_sha']
        wire,cost=adapt(dict(q,messages=after))
        assert sha256(enc(q)).hexdigest()==rec['input_sha']
        rows.append(dict(turn=i,original=rec['expected'],submitted=rec['submitted'],
                         revised=cost['expected'],available=32760-cost['expected'],
                         fits=bool(wire),changes=changes,images=cost['images']))
    return dict(tag=tag,run=d.name,inputs=total,changed=rows)


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF320'
    print(json.dumps(dict(code=(job/'code').read_text().strip(),job=job.name,
              results=[recompute(k) for k in ('319','314','309')],
              scope='Reconstructed tool views on identical inputs. No new generation, dispatch or task score.'),
              indent=1,allow_nan=False))
