"""Independent S015 selected raw calls and full physical ledger, no generation/physics."""
import hashlib,json,os
from pathlib import Path

def main(root):
    root=Path(root);p=root/'raw/4f37b17d0a924bafab5fff5ddb2c54ce'
    ledger=[json.loads(x) for x in next(p.glob('[0-9a-f]'*32+'.jsonl')).read_text().splitlines()];a11=[json.loads(x) for x in (p/'evaluation/a11.jsonl').read_text().splitlines()]
    settle=next(r['objects']['19']['xyz'] for r in a11 if r['terminal'] and r['key'][0]=='init')
    good=[r for r in a11 if {f[0] for f in r['fingers'] if f[1]==19 and f[2]} >= {15,17} and not r['objects']['19']['links']]
    assert good
    rise=max(r['objects']['19']['xyz'][2]-settle[2] for r in good)
    negative_y=min(r['objects']['19']['xyz'][1]-settle[1] for r in good)
    assert rise>.06 and negative_y<-.05
    selected=[];unknown=None
    for i in [8,23,25,26,27,30]:
        response=json.loads((p/f'{i}.response').read_text());call=response['choices'][0]['message']['tool_calls'][0]
        receipt=next(r['result'] for r in ledger if r['kind']=='receipt' and r.get('call_id')==call['id'])
        # Only assert delivery for successors actually included in the peer package.
        nextwire=p/f'{i+1}.wire';delivered=False
        if nextwire.exists():
            msg=next(json.loads(m['content']) for m in json.loads(nextwire.read_text())['messages'] if m.get('tool_call_id')==call['id'])
            received=msg.get('receipt',msg)
            assert all(received[k]==v for k,v in receipt.items());delivered=True
        selected.append(dict(turn=i,tool=call['function']['name'],status=receipt.get('status'),contact=receipt.get('body',{}).get('contact_checks'),successor_raw_present=nextwire.exists(),receipt_delivered=delivered))
        if i==8:assert receipt['body']['contact_checks']['empty'] is True
        if i in [25,26,27]:assert receipt['body']['contact_checks']['opposed_recent'] is True and not receipt['body']['contact_checks']['supported']
        if i==30:assert receipt['status']=='unknown';unknown=receipt['execution']
    audit=[json.loads(x) for x in (p/'control/audit.jsonl').read_text().splitlines()]
    assert audit[-1]['receipt']['execution']==unknown and audit[-1]['receipt']['first']['reason']=='support recontact'
    assert audit[-1]['receipt']['stop_confirmed'] is None
    wire33=json.loads((p/'33.wire').read_text())
    assert any(m.get('role')=='user' and 'yellow rectangular box' in str(m.get('content')) for m in wire33['messages'])
    after_unknown=next(r for r in ledger if r['kind']=='receipt' and r.get('result',{}).get('execution')==unknown)
    later=[r for r in ledger if r['kind']=='dispatch' and int(r['id'].split('/')[-1])>int(after_unknown['id'].split('/')[-1])];assert not later
    out=dict(contributor='Monitor',peer_fixed='001b4a1a',run=p.name,settled_initial_target_xyz=settle,bilateral_unsupported_records=len(good),max_rise_from_settled_initial_m=rise,minimum_world_y_delta_m=negative_y,selected_calls=selected,unknown_execution=unknown,subsequent_task_dispatches=0,model_calls=0,physical_integrations=0,scope='Full supplied physical ledger and selected original response/successor wire only; missing intermediate model requests not invented. Max rise and negative-Y extrema need not occur at same sample. Not whole-task placement success or unique failure cause.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

if __name__=='__main__':
    import sys
    main(sys.argv[1])
