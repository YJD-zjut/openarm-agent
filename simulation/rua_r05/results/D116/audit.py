"""Count contradictory tool feedback actually delivered, not unique measurements."""
import json, hashlib, sys
from pathlib import Path

def audit(root):
    ledger, = root.glob('?'*32+'.jsonl')
    wires = {}
    for line in ledger.open():
        event=json.loads(line)
        if event['kind']=='preflight':
            wires[event['turn']]=event['wire']
    counts=dict(enabled=0, disabled=0, conflicting=0, consistent_legacy=0, delta_proposals=0)
    detail=[]
    for n,h in sorted(wires.items()):
        raw=(root/f'{n}.wire').read_bytes()
        if hashlib.sha256(raw).hexdigest()!=h:
            raise ValueError('wire hash')
        w=json.loads(raw)
        opts=[t['function']['parameters']['properties']['frame']['enum']
              for t in w.get('tools',[]) if t['function']['name']=='move']
        if not opts:
            continue
        enabled='world_delta' in opts[0]
        counts['enabled' if enabled else 'disabled']+=1
        bad=sum('world vector m; no direct move mode' in str(m.get('content'))
                for m in w['messages'] if m['role']=='tool')
        if bad:
            counts['conflicting' if enabled else 'consistent_legacy']+=1
            detail.append([n,bad])
        resp=json.loads((root/f'{n}.response').read_bytes())
        for call in resp['choices'][0]['message'].get('tool_calls') or []:
            f=call['function']
            if f['name'] in ('move','preview_move') and json.loads(f['arguments']).get('frame')=='world_delta':
                counts['delta_proposals']+=1
    return dict(root=root.name,**counts,delivered_turn_and_messages=detail)

if __name__=='__main__':
    print(json.dumps([audit(Path(p)) for p in sys.argv[1:]],indent=2))
