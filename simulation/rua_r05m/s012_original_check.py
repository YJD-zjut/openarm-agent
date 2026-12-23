"""Read-only S012 reference-frame physical and selected model-input audit."""
import hashlib,json,os
from pathlib import Path

def main(root):
    root=Path(root);p=root/'raw/3af7684654154fd68b7a2445672f38d2'
    ledger=[json.loads(x) for x in next(p.glob('[0-9a-f]'*32+'.jsonl')).read_text().splitlines()];a11=[json.loads(x) for x in (p/'evaluation/a11.jsonl').read_text().splitlines()]
    answer=next(r for r in ledger if r['kind']=='answer');cut=int(answer['id'].split('/')[-1]);keys={r['result']['execution'] for r in ledger if r['kind']=='receipt' and int(r['id'].split('/')[-1])<cut and r.get('result',{}).get('execution')}
    first=[r for r in a11 if r['key'][0]=='init' or r['key'][0] in keys];settled=next(r for r in first if r['key'][0]=='init' and r['terminal'])
    initial=settled['objects']['19']['xyz'];held=[r for r in first if {f[0] for f in r['fingers'] if f[1]==19 and f[2]} >= {15,17} and not r['objects']['19']['links']]
    high=next(r for r in held if r['objects']['19']['xyz'][2]-initial[2]>.03)
    yhigh=first[-1]['objects']['19']['xyz'][1]-high['objects']['19']['xyz'][1];net=first[-1]['objects']['19']['xyz'][1]-initial[1]
    assert -.053<yhigh<-.05 and -.047<net<-.045
    blueinit=settled['objects']['21']['xyz'];blueheld=[r for r in a11 if {f[0] for f in r['fingers'] if f[1]==21 and f[2]} >= {15,17} and not r['objects']['21']['links']]
    peak=max(r['objects']['21']['xyz'][2]-blueinit[2] for r in blueheld);assert peak>.058
    response=json.loads((p/'285.response').read_text());call=response['choices'][0]['message']['tool_calls'][0];args=json.loads(call['function']['arguments'])
    assert call['function']['name']=='move' and args['frame']=='world' and args['xyz_m']==[0,0,.06]
    wire=json.loads((p/'285.wire').read_text());tool=next(t['function'] for t in wire['tools'] if t['function']['name']=='move');assert 'absolute' in json.dumps(tool).lower()
    rec=next(r['result'] for r in ledger if r['kind']=='receipt' and r.get('call_id')==call['id']);assert rec['status']=='unknown'
    received=next(json.loads(m['content']) for m in json.loads((p/'286.wire').read_text())['messages'] if m.get('tool_call_id')==call['id']);received=received.get('receipt',received);assert all(received[k]==v for k,v in rec.items())
    end=next(r for r in reversed(ledger) if r['kind']=='end');assert end['unknown'] and end['locked']
    out=dict(contributor='Monitor',peer_fixed='001b4a1a',first_task=dict(final_y_from_settled_initial_m=net,final_y_from_first_high_held_sample_m=yhigh,first_high_sample_time=high['time']),second_body21=dict(max_free_bilateral_rise_m=peak,records=len(blueheld)),actual_turn285=args,world_absolute_schema_delivered=True,unknown_receipt_delivered_next_turn=True,end=end,model_calls=0,physical_integrations=0,scope='Different physical Y reference questions and selected original wire semantics, not posthoc score change, corrected-action success or whole-run supervision readiness.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

if __name__=='__main__':
    import sys
    main(sys.argv[1])
