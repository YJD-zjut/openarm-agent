"""Offline. Exact accepted input bytes, not equivalent information or usage."""
import base64, hashlib, json, sys
from collections import Counter
from pathlib import Path

def sha(b):return hashlib.sha256(b).hexdigest()

def check(root):
    events=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    assert events[-1]['kind']=='end'
    accepted={e['wire'] for e in events if e['kind']=='delivery' and e['accepted_response']}
    output={e['call_id']:e['grid']['image_sha256'] for e in events if e['kind']=='gallery_prepared'}
    seen,produced,rows=set(),set(),[]
    n=Counter()
    for e in events:
        if e['kind']!='preflight':continue
        t=e['turn']
        raw=(root/f'{t}.wire').read_bytes()
        assert sha(raw)==e['wire'] and e['wire'] in accepted
        images=set()
        for m in json.loads(raw)['messages']:
            if isinstance(m['content'],list):
                for p in m['content']:
                    if p['type']=='image_url':
                        images.add(sha(base64.b64decode(p['image_url']['url'].split(',')[1],validate=True)))
        response=json.loads((root/f'{t}.response').read_bytes())
        u=response['usage']
        n.update(requests=1,prompt=u['prompt_tokens'],generated=u['completion_tokens'],images_unique_within_turn=len(images),images_reexposed=len(images&seen))
        seen.update(images)
        for call in response['choices'][0]['message'].get('tool_calls') or []:
            name=call['function']['name']
            n['calls_'+name]+=1
            h=output.get(call['id'])
            if h:
                state=('in_wire' if h in images else 'previously_visible_absent' if h in seen
                       else 'prepared_before_unseen' if h in produced else 'first')
                n[state]+=1
                rows.append([t,h,state,u['total_tokens']])
                produced.add(h)
    assert len(rows)==len(output)
    return dict(root=root.name,counts=n,galleries=rows)

if __name__=='__main__':
    print(json.dumps([check(Path(r)) for r in sys.argv[1:]],indent=2))
