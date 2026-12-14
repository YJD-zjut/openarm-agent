"""Pre-training staging dry run. No approved examples and no optimizer."""
from pathlib import Path
import hashlib,json,sys,base64
from collections import Counter
from pool18e import get,images
src=Path(sys.argv[1])
def records(name):
    rows=list(map(json.loads,(src/(name+'.jsonl')).read_text().splitlines()))
    assert len(set(r['id'] for r in rows))==len(rows)
    return {r['id']:r for r in rows}
a=records('actors');b=records('supervision')
assert a.keys()==b.keys()
counts=Counter();unique={};families={};reject=Counter()
for k,x in a.items():
    assert not x['approved'] and not b[k]['approved']
    assert not set(x)&{'evidence','physical','end_predicate','terminal','flags'}
    f=Path(x['input']);assert hashlib.sha256(f.read_bytes()).hexdigest()==x['input_sha']
    d=get(f);answer=get(Path(x['output']))
    assert images(d)==x['images']
    counts['turns']+=1
    for m in d['messages']:
        if not isinstance(m.get('content'),list):continue
        for c in m['content']:
            if c['type']!='image_url':continue
            data=base64.b64decode(c['image_url']['url'].split(',',1)[1],validate=True)
            assert data.startswith(b'\x89PNG')
            h=hashlib.sha256(data).hexdigest()
            unique[h]=len(data)
            families.setdefault(h,set()).add(x['family'])
            counts['image_refs']+=1;counts['image_bytes']+=len(data)
    reject.update(b[k]['flags'])
    if 'choices' not in answer:continue
    message=answer['choices'][0]['message']
    for call in message.get('tool_calls') or []:
        counts['call_attempts']+=1
        try:json.loads(call['function']['arguments'])
        except ValueError:counts['parse_failure']+=1
print(json.dumps(dict(counts=counts,unique_images=len(unique),unique_bytes=sum(unique.values()),cross_family_exact_duplicates=sum(len(v)>1 for v in families.values()),flags=reject,approved=0)))
