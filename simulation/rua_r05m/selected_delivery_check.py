"""Read-only selected peer model-call/ledger/successor-wire identity audit."""
import hashlib,json,os
from pathlib import Path

def main(root):
    root=Path(root);manifest=json.loads((root/'manifest.json').read_text());episodes=[]
    for tag in ['R05S011','R05S012','R05S013','R05S014','R05S015']:
        uid=next(k.split('/')[0] for k in manifest[tag]['files'] if k.endswith('actual.xml'));p=root/'raw'/uid
        ledger=[json.loads(x) for x in next(p.glob('[0-9a-f]'*32+'.jsonl')).read_text().splitlines()];entries=[]
        for f in sorted(p.glob('*.response'),key=lambda q:int(q.stem)):
            n=int(f.stem);response=json.loads(f.read_text());wire=json.loads(f.with_suffix('.wire').read_text());msg=response['choices'][0]['message']
            advertised={t['function']['name'] for t in wire['tools']}
            for call in msg.get('tool_calls',[]):
                name=call['function']['name'];assert name in advertised
                receipts=[r for r in ledger if r['kind']=='receipt' and r.get('call_id')==call['id']]
                assert len(receipts)<=1
                nextfile=p/f'{n+1}.wire';status=None;matched=[];missing=[]
                if receipts:status=receipts[0]['result'].get('status')
                if nextfile.exists():
                    later=json.loads(nextfile.read_text());delivered=[m for m in later['messages'] if m.get('tool_call_id')==call['id']]
                    assert len(delivered)==1
                    payload=json.loads(delivered[0]['content']);payload=payload.get('receipt',payload)
                    if receipts:
                        original=receipts[0]['result']
                        for k,v in original.items():
                            if k in payload:
                                assert payload[k]==v,(tag,n,name,k)
                                matched.append(k)
                            else:missing.append(k)
                entries.append(dict(turn=n,call_id=call['id'],tool=name,args=json.loads(call['function']['arguments']),ledger_receipt_present=bool(receipts),ledger_status=status,successor_wire_supplied=nextfile.exists(),matching_delivered_fields=matched,ledger_fields_not_in_payload=missing))
        episodes.append(dict(tag=tag,run=uid,entries=entries))
    out=dict(contributor='Monitor',peer_fixed='001b4a1a',episodes=episodes,model_calls=0,physical_integrations=0,scope='Only supplied selected original calls and adjacent actual input, with field matching where original ledger receipt exists. Missing ledger kind/next wire is not failure and does not prove delivery. No full trace policy/semantic correctness claim.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('selected calls checked',sum(len(x['entries']) for x in episodes))

if __name__=='__main__':
    import sys
    main(sys.argv[1])
