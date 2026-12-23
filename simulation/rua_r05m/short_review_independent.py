"""Read-only raw D098-101 review request/response image and accounting audit."""
import hashlib,json,os
from pathlib import Path

def image_refs(wire):
    result=[]
    for m in wire['messages']:
        if isinstance(m.get('content'),list):
            for part in m['content']:
                if part.get('type')=='image_url':result.append(part['image_url']['url'])
    return result

def main(root,original,deadline):
    root=Path(root);original=Path(original);w0=json.loads(original.read_text());images=image_refs(w0);assert len(images)==2
    groups=[];wires={};total=0
    for i in range(98,102):
        tag=f'R05D{i:03}';raw=(root/f'{tag}.wire').read_bytes();rraw=(root/f'{tag}.response').read_bytes();w=json.loads(raw);r=json.loads(rraw);m=json.loads((root/f'{tag}.json').read_text())
        assert hashlib.sha256(raw).hexdigest()==m['sha'] and hashlib.sha256(rraw).hexdigest()==m['response_sha']
        assert image_refs(w)==images and w['tools']==[]
        assert r['choices'][0]['finish_reason']=='stop' and not r['choices'][0]['message'].get('tool_calls')
        assert m['total']==r['usage']['total_tokens'] and m['text']==r['choices'][0]['message']['content']
        assert w['max_tokens']+r['usage']['prompt_tokens']==32760
        wires[i]=w;total+=m['total'];groups.append(dict(tag=tag,effort=w['reasoning_effort'],tokens=m['total'],recorded_http_s=m['seconds'],within_original_margin=m['seconds']<float(deadline),basket_word_in_text='basket' in m['text'].lower(),finish='stop'))
    assert wires[99]==w0 and total==4877
    for a,b in [(98,99),(100,101)]:
        wa=dict(wires[a]);wb=dict(wires[b]);wa.pop('max_tokens');wb.pop('max_tokens');wa.pop('reasoning_effort');wb.pop('reasoning_effort');assert wa==wb
    assert sum(g['tokens'] for g in groups[2:])==2025
    out=dict(contributor='Monitor',groups=groups,total_tokens=total,new_short_pair_tokens=2025,model_image_payload_sha256=[hashlib.sha256(x.encode()).hexdigest() for x in images],original_low_wire_identical=True,model_calls=0,physical_integrations=0,scope='Identical actual encoded model image payloads and response hashes/accounting. HTTP durations are original client records, not independent server benchmarks; word presence is not visual accuracy or causal proof. Proposed offline text never dispatched as a robot action.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

if __name__=='__main__':
    import sys
    main(*sys.argv[1:])
