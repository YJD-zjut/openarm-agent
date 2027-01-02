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


def recompute(tag,*,rolling=False,linked=False,row_errors=False):
    assert not linked or rolling
    h,d,get=records(tag)
    hist=json.loads(get('history.json'))
    assert h['binding']['history']==('linked_window' if row_errors else 'rolling_window' if linked else 'measured_window' if rolling else 'event_window')
    before_tokens=after_tokens=0
    total=len(list(d.glob('*.request.json')))
    rows=[]
    for i in range(total):
        q=fact(tag,str(i)+'.request.json')
        rec=fact(tag,str(i)+'.log')
        assert rec['input_sha']==sha256(enc(q)).hexdigest()
        before=q['messages']
        before_tokens+=rec['expected']
        source=hist[:len(before)]
        s=session(source)
        base=cells(journal(source,s.receipts),s.receipts,mode='receipts')
        start,ids=tasks(source,base,s.receipts,s.issued)
        original,indices=project(source,start,s.receipts,s.issued,run=d.name,measured=rolling,rolling=linked,linked=row_errors)
        verify_views(source,before,d.name,ids,indices,measured=rolling,rolling=linked,linked=row_errors)
        variant,updated=project(source,start,s.receipts,s.issued,run=d.name,measured=True,rolling=rolling,linked=linked,row_errors=row_errors)
        if variant==original:
            after_tokens+=rec['expected']
            continue
        last=max(j for j,m in enumerate(source) if m['role']=='tool')
        assert original[last]==variant[last]
        after=list(before)
        changes=[]
        for j,(a,b) in enumerate(zip(original,variant,strict=True)):
            if row_errors and a.get('role')=='tool':
                receipt=s.receipts[a['tool_call_id']]
                if any(c['tool']=='placement_probes' and any('error' in z for z in c['result'].get('rows',[]))
                       for c in receipt['components']):
                    assert a==b==before[j]
            if a==b:continue
            assert before[j]==a and a['role']==b['role']=='tool'
            key=b['tool_call_id']
            assert key==a['tool_call_id'] and key in updated
            r=recover(s,key)
            if not rolling:assert not measured_stop(d.name,r)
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
                if rolling:
                    for k in ('observation_before','surface_tracking','wrist_evidence','elapsed',
                              'placement_bound','archived_frames','refresh_required','landing_observation','scene_changes','surface_span'):
                        assert exact(brief.get(k),src.get(k)),k
                    assert brief['observed_end_s']==src['body_measurement']['sim_time']
                    if linked and 'tcp_position_base_m' in brief and not src.get('motion_readback'):
                        assert [brief['tcp_position_base_m'][k] for k in 'xyz']==[row[3] for row in src['body']['end_tcp'][:3]]
                    if src.get('motion_readback'):
                        m=src['motion_readback']
                        new_m=brief['motion_readback']
                        for k in ('start_s','end_s','delta_base_mm','start_slider_mm'):
                            assert exact(m[k],new_m[k])
                        if 'observed_end' in new_m:
                            # event_window.summary preserves the complete path.
                            assert exact(m,new_m)
                        else:
                            for k in ('tcp_base_m','slider_mm'):
                                assert exact(m['observed_end'][k],new_m[k])
                    if src.get('execution_guard_state') is not None:
                        assert brief['locked_at_end'] is src['execution_guard_state']['locked'] is False
                detail.append(dict(tool=old['tool'],id=c,operation=src.get('operation_number')))
            changes.append(dict(index=j,key=key,children=detail))
            after[j]=b
        verify_views(source,after,d.name,ids,updated,measured=True,rolling=rolling,linked=linked,row_errors=row_errors)
        assert hashes(before)==hashes(after)==rec['image_sha']
        wire,cost=adapt(dict(q,messages=after))
        assert sha256(enc(q)).hexdigest()==rec['input_sha']
        after_tokens+=cost["expected"]
        rows.append(dict(turn=i,original=rec['expected'],submitted=rec['submitted'],
                         revised=cost['expected'],available=32760-cost['expected'],
                         fits=bool(wire),changes=changes,images=cost['images']))
    data=dict(tag=tag,run=d.name,inputs=total,changed=rows)
    if rolling:data.update(draft_total_before=before_tokens,draft_total_after=after_tokens)
    return data


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name in ('R08OF320','R08OF323','R08OF331','R08OF341')
    row_errors=job.name=='R08OF341'
    linked=row_errors or job.name=='R08OF331'
    rolling=linked or job.name=='R08OF323'
    tags=('332','336','337') if row_errors else ('322','324','330') if linked else ('321',) if rolling else ('319','314','309')
    print(json.dumps(dict(code=(job/'code').read_text().strip(),job=job.name,
              results=[recompute(k,rolling=rolling,linked=linked,row_errors=row_errors) for k in tags],
              scope='Reconstructed tool views on identical inputs. No new generation, dispatch or task score.'),
              indent=1,allow_nan=False))
