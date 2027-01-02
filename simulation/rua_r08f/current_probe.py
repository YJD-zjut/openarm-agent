"""F282. Compare only already closed, unsent local requests at the exact tokenizer."""
from hashlib import sha256
import json
from .area_probe import fact
from .current_window import preflight,count_images_in_messages
from .desktop import adapt,hashes,enc
from .gap_audit import records
from .task_window import project
from .task_window_probe import session,check
from .vision_replay import from_archive,VisionWindow


def compare(tag):
    h,p,get=records(tag)
    i=max(int(x.name.split('.')[0]) for x in p.glob('*.request.json'))
    d=fact(tag,f'{i}.log')
    assert not d['submitted'] and d['terminal']=='context_limit'
    q=json.loads(get(f'{i}.request.json'))
    assert d['input_sha']==sha256(enc(q)).hexdigest()
    baseline=q['messages']
    hist=json.loads(get('history.json'))[:len(baseline)]
    s=session(hist)
    after,ids=project(hist,baseline,s.receipts,s.issued)
    check(hist,baseline,after,ids,s)
    readings=[]
    def count(query):
        wire,row=adapt(query)
        assert bool(wire)==(row['expected']<32760) and hashes(query['messages'])==row['image_sha']
        readings.append(dict(tokens=row['expected'],images=row['images'],
                             available=32760-row['expected'],submitted=False))
        return row['expected']
    assert count(q)==d['expected']
    w=VisionWindow()
    w.prompt=fact(tag,f'{i-1}.log')['expected']
    cur=dict(q,messages=after)
    out,summary=preflight(cur,baseline,w,s.receipts,from_archive(p,get),count)
    new=count(out)
    changes=[j for j,(a,b) in enumerate(zip(after,out['messages'],strict=True)) if a!=b]
    assert len(changes)==len(summary.get('groups',[]))
    for j in changes:
        assert after[j]['role']=='user' and type(after[j]['content']) is list
        assert out['messages'][j]['content'].startswith('Archived D415/D435 RGB')
    assert q==json.loads(get(f'{i}.request.json')) and after[-1]==out['messages'][-1]
    assert all(a==b for a,b in zip(after,out['messages']) if a['role']!='user')
    assert count_images_in_messages(out['messages'])==readings[-1]['images']
    return dict(job=h['job'],run=p.name,turn=i,previous=w.prompt,original=readings[0],
        input_before_pressure=readings[1] if len(readings)==3 else None,prior_receipts=ids,
        final=readings[-1],fits=new<32760,images_changed=changes,checked=summary)


if __name__=='__main__':
    assert __debug__
    print(json.dumps(dict(contrasts=[compare(t) for t in ('271','278','281')],
        scope='Independent closed final requests, original chronology, no model, cache or actuator.'),
        indent=1,allow_nan=False))
