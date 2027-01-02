"""Reconcile hypotheses without rerunning any existing operation or model."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter
from rua_r08m.foundation.controls import check_sensor
from .area_probe import fact
from .cell_view import compact,display,exact
from .desktop import adapt,enc,hashes
from .gap_audit import records
from .observed_sweep import preview,level_preview
from .fixtures import LEVEL


def count(tag,call,prediction):
    i=call['i']+1
    key=call['id']
    q=fact(tag,f'{i}.request.json')
    log=fact(tag,f'{i}.log')
    assert log['submitted'] and log['input_sha']==sha256(enc(q)).hexdigest()
    msg,=[m for m in q['messages'] if m.get('tool_call_id')==key]
    actual=json.loads(msg['content'])
    assert exact(actual,display(key,call['result'],mode='receipts'))
    v=deepcopy(call['result'])
    c,=v['components']
    if exact(v['output'].get('result'),c['result']):v['output']['result']=c['result']
    c['result']['support_map']=prediction
    alt=display(key,v,mode='receipts')
    assert exact(alt['components'][0]['result']['support_map'],prediction)
    msg['content']=compact(alt)
    wire,rec=adapt(q)
    assert wire and hashes(wire['messages'])==log['image_sha']
    return dict(turn=i,old_tokens=log['expected'],with_map=rec['expected'])


def data(tag):
    h,d,get=records(tag)
    ops=json.loads(get('operations.json'))
    steps=json.loads(get('stages.json'))
    for call in json.loads(get('events.json'))['calls']:
        for c in call['result'].get('components',[]):
            r=c['result']
            if not (c['tool']=='execute_grasp_attempt' and r.get('status')=='completed'
                    and r.get('feedback_end')):continue
            k=r['operation_number']
            op=ops[k-1]
            assert op['attempt_id']==r['attempt_id'] and op['operation_number']==k
            ref='feedback/'+r['feedback_end']['evidence_id']+'/'
            for name in ('source.json','d415.npz','d415.png','d435.npz'):get(ref+name)
            wrist=op['alignment']['estimate']['d435']
            close,=[s for s in steps if s['label']=='close'
                    and op['actual_before']['sim_time']<=s['initial_time']<op['actual_after']['sim_time']]
            trace=[]
            t=perf_counter()
            read=level_preview if h['binding']['fixture'] in LEVEL else preview
            report=read(d,c['id'],r,close,wrist,details=trace)
            elapsed=perf_counter()-t
            check_sensor(report)
            yield h,d,call,c,dict(operation=k,cid=c['id'],attempt=r['attempt_id'],view=report,
                                  yaw_checks=trace,compute_s=elapsed)


def frozen():
    src=Path(__file__).parent/'F310'
    ref=(src/'report.json').read_bytes()
    digest=sha256(ref).hexdigest()
    assert digest+'  runs/r08-jobs/R08OF310/report.json' in (src/'originals.sha256').read_text().splitlines()
    runs=[]
    for trial in json.loads(ref)['rows']:
        tag=trial['tag']
        used={x['op']:x for x in trial['episodes'] if not x.get('missing')}
        if not used:continue
        for h,d,call,c,row in data(tag):
            prior=used.pop(row['operation'])
            assert d.name==trial['run'] and row['attempt']==prior['attempt']
            pred=row['view']
            assert [v[:-1] for v in pred['rows']]==prior['measured']['rows']
            assert prior['disagree']==[]
            rows=[dict(xy=v[:2],nominal=v[-1]=='nominal',reference=v[:2] in prior['both'],
                       stages=v[-1]) for v in pred['rows']]
            runs.append(dict(tag=tag,**row,paired=rows,draft=count(tag,call,pred)))
        assert not used
    return dict(baseline=digest,tests=runs,scope='Offline statements bound to archived observations. '
                'No payload or true-world inputs to prediction. References are approximate '
                'rigid checks, not realized motion. Timings include cache hits.')


def delivered(tag):
    out=[]
    for h,d,call,c,row in data(tag):
        assert exact(c['result']['support_map'],row['view'])
        rt=list(map(json.loads,records(tag)[2]('runtime.jsonl').splitlines()))
        sample,=[v for v in rt if v['event']=='measured_support' and v['cid']==c['id']]
        assert sample['error'] is None and sample['attempt']==row['attempt']
        assert sample['source']==row['view']['source']
        turn=next((a['turn'] for a in h['program']['streams'] if a['turn']>call['i']),None)
        seen=False
        if turn is not None:
            contents=fact(tag,str(turn)+'.wire')['messages']
            msg,=[m for m in contents if m.get('tool_call_id')==call['id']]
            for item in json.loads(msg['content']).get('components',[]):
                if item['id']==c['id']:
                    seen=exact(item['result'].get('support_map'),row['view'])
        row.update(prepared_ns=sample['elapsed_ns'],next_turn=turn,displayed=seen)
        out.append(row)
    return dict(tag=tag,items=out)


if __name__=='__main__':
    assert __debug__
    print(json.dumps(frozen(),indent=1,allow_nan=False))
