"""Independent read-only S018 dispatch/query/receipt reconciliation."""
import hashlib,json,os
from pathlib import Path

def main(root):
    root=Path(root);p=root/'raw/12f54d451dd74c6cbcddde9d2bb82a4b'
    def read(name):return json.loads((p/name).read_text())
    def lines(path):return [json.loads(x) for x in (p/path).read_text().splitlines()]
    ledger=lines('6b1132b402a14cbf9e3e45c3a3fb50c7.jsonl');controls=lines('control/audit.jsonl')
    call=read('25.response')['choices'][0]['message']['tool_calls'][0]
    assert call['function']['name']=='execute_plan' and json.loads(call['function']['arguments'])=={'ref':'p16'}
    actual=next(r['result'] for r in ledger if r['kind']=='receipt' and r.get('call_id')==call['id'])
    assert actual['status']=='interrupted' and actual['actual_steps']==22 and actual['stage']=='partial'
    delivered=next(json.loads(m['content'])['receipt'] for m in read('26.wire')['messages'] if m.get('tool_call_id')==call['id'])
    assert {k:delivered[k] for k in actual}==actual
    schema=next(t['function'] for t in read('26.wire')['tools'] if t['function']['name']=='last_receipt')
    assert schema['parameters'].get('properties',{})=={}
    query=[]
    for i in [26,27]:
        c=read(f'{i}.response')['choices'][0]['message']['tool_calls'][0]
        assert c['function']['name']=='last_receipt' and json.loads(c['function']['arguments'])=={'index':53}
        msg=next(json.loads(m['content']) for m in read(f'{i+1}.wire')['messages'] if m.get('tool_call_id')==c['id'])
        query.append(dict(turn=i,call_id=c['id'],arguments={'index':53},result=msg))
        assert c['id']!=call['id']
        assert not any(m.get('tool_call_id')==call['id'] for m in read(f'{i+1}.wire')['messages'])
    a=controls[-1];assert a['receipt']['steps']==22 and a['receipt']['first']['sample']==[22,14]
    measure=lines('evaluation/a11.jsonl');target=[r['objects']['21']['xyz'][2] for r in measure]
    assert max(target)==target[0] and not any(21 in f[:2] for r in measure for f in r['fingers'])
    peak=0;preview_args=[]
    for i in range(1,29):
        msg=read(f'{i}.response')['choices'][0]['message']
        for c in msg.get('tool_calls',[]):
            if c['function']['name']=='preview_move':preview_args.append(json.loads(c['function']['arguments']))
    assert len(preview_args)==16 and all(x.get('yaw_world_rad',0)==0 for x in preview_args)
    tokens=sum(read(f'{i}.response')['usage']['total_tokens'] for i in range(1,29));assert tokens==495194
    final=read('28.response')['choices'][0]['message']['content'];assert 'never ran' in final
    out=dict(contributor='Monitor',archive_sha256=hashlib.sha256((root/'evidence.tar.xz').read_bytes()).hexdigest(),root_requests=28,root_tokens=tokens,actual_execution=actual['execution'],actual_steps=22,dispatch_feedback_delivered_turn=26,first_guard_exception=[22,14],query_errors=query,original_receipt_absent_in_turns=[27,28],preview_count=16,all_preview_yaw_zero=True,target_max_rise_m=0.0,final_incorrect_claim='execute_plan never ran',model_calls=0,physical_integrations=0,scope='Independent raw identities and actual message boundary audit; does not establish unique model/pagination cause or counterfactual success of a different query.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

if __name__=='__main__':
    import sys
    main(sys.argv[1])
