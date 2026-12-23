"""Reconcile archived capture/request/return/read timestamps, no model or simulation."""
import json,hashlib,os
from pathlib import Path

def main(root):
    root=Path(root);p=root/'raw/70cd3386310f4eb6a2edc74058de63af';q=next((p/'reviews').iterdir())
    def lines(file):return [json.loads(x) for x in file.read_text().splitlines()]
    ledger=lines(next(p.glob('[0-9a-f]'*32+'.jsonl')));clock=lines(p/'clock.jsonl')
    zero=next(r['ns'] for r in clock if r['kind']=='sample' and r['step']==47)
    attached=next(r for r in ledger if r['kind']=='review_attached');returned=next(r for r in ledger if r['kind']=='review_motion_returned')
    candidate=json.loads((q/'candidate-1.json').read_text());result=json.loads((q/'result.json').read_text());packet=result['packet'];source=packet['source']
    assert attached['reference']==returned['reference']==q.name
    assert source['run']==p.name and source['step']==15
    assert source['evidence']=='sha256:'+hashlib.sha256((p/'r05-frame-15.npz').read_bytes()).hexdigest()
    assert candidate['response_sha']==hashlib.sha256((q/'1.response').read_bytes()).hexdigest()
    assert packet['response_sha']==candidate['response_sha']
    assert attached['started_ns']<=source['capture_ns']<=source['received_ns']<=packet['send_ns']<returned['returned_ns']<packet['response_ns']<=packet['ready_ns']<=result['finished_ns']
    response=json.loads((q/'1.response').read_text());assert response['usage']['total_tokens']==2041 and response['choices'][0]['finish_reason']!='length'
    root_tokens=0;calls=[];seen_text=[]
    for file in sorted(p.glob('*.response'),key=lambda x:int(x.stem)):
        r=json.loads(file.read_text());root_tokens+=r['usage']['total_tokens'];calls.extend(c['function']['name'] for c in r['choices'][0]['message'].get('tool_calls',[]))
        wire=json.loads(file.with_suffix('.wire').read_text())
        seen_text.extend(m.get('content') for m in wire['messages'] if m.get('role')=='tool')
    assert root_tokens==141016 and 'read_review' not in calls
    assert not any(result['text'] in str(t) for t in seen_text)
    preflight=next(r for r in ledger if r['kind']=='preflight' and r['wall_ns']>returned['returned_ns'])
    charge=next(r for r in ledger if r['kind']=='charge' and r['wall_ns']>returned['returned_ns'])
    assert preflight['wall_ns']<packet['response_ns']<charge['wall_ns']
    relative={k:(v-zero)/1e9 for k,v in dict(command_start=next(r['ns'] for r in clock if r['kind']=='input' and r['step']==11),capture=source['capture_ns'],received=source['received_ns'],send=packet['send_ns'],motion_return=returned['returned_ns'],response=packet['response_ns'],ready=packet['ready_ns'],main_preflight=preflight['wall_ns'],main_charge=charge['wall_ns']).items()}
    reported=json.loads((root/'timing.json').read_text())['seconds_relative_to_last_sample'];assert all(abs(relative[k]-reported[k])<1e-9 for k in relative)
    out=dict(contributor='Monitor',archive_sha256=hashlib.sha256((root/'raw.tar.xz').read_bytes()).hexdigest(),run=p.name,relative_s=relative,root_tokens=root_tokens,delegated_tokens=2041,review_attachment_relative_s=(attached['started_ns']-zero)/1e9,root_calls=calls,read_review_called=False,full_review_text_in_tool_messages=False,model_calls=0,physical_integrations=0,scope='Raw metadata/source hash/response hash and actual root message reconciliation. No duplicate inference, physical reproduction, pixel recognition or causal attribution of all service waiting.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

if __name__=='__main__':
    import sys
    main(sys.argv[1])
