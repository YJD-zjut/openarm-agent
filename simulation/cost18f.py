"""Calculate paired costs and separate prefix amortization from actual billed requests."""
from pathlib import Path
import json,sys,math
def load(p):return json.loads(p.read_text())
for line in Path(sys.argv[1]).read_text().splitlines():
    r=json.loads(line);p=Path('runs')/r['run']
    pre=[];review={}
    if r.get('q'):
        pre=load(p.parent/r['q']['run']/'events.json')['requests'][:r['forced']]
        if (p/'review.response.json').exists():review=load(p/'review.response.json')
    used=review['response'].get('usage',{}).get('total_tokens') if isinstance(review.get('response'),dict) else None
    obj=r['objects'];rel=None
    if 'cream_cheese_1' in obj and 'akita_black_bowl_1' in obj:
        rel=1000*math.dist(*[obj[n]['end'][:2] for n in ('cream_cheese_1','akita_black_bowl_1')])
    pre_t=sum(t['usage']['total_tokens'] for t in pre)
    terminal=load(p/'history.json')[-1]
    print(json.dumps(dict(group=r['group'],key=r['key'],actual_actor_tokens=r['tokens'],prefix_tokens=pre_t,
        reviewer_tokens=used,reviewer_s=review.get('seconds'),equivalent_tokens=pre_t+r['tokens']+(used or 0),
        new_requests=r['attempts']-r['forced']+int(bool(review)),wall_s=r['wall_s'],
        final_xy_mm=rel,final_predicate=r['official'],final_turn=terminal['role'],steps=r['steps'],
        ever=sum(json.loads(l)['success'] for l in (p/'evaluation/trace.jsonl').read_text().splitlines()))))
