"""Offline manifest only. Physical review is never an instruction or a label to imitate."""
from fixtures18f import *
from pool18e import images,get
import hashlib,sys
targets=dict(P='chocolate_pudding_1',J='orange_juice_1',C='cream_cheese_1')
def emit(audit,out):
    out=Path(out);out.mkdir()
    seen=set()
    with (out/'actors.jsonl').open('x') as a,(out/'supervision.jsonl').open('x') as b,(out/'pairs.jsonl').open('x') as c:
        for line in Path(audit).read_text().splitlines():
            r=json.loads(line);g,k=r['group'],r['key']
            p=Path('runs')/r['run'];e=get(p/'events.json')
            n=r['forced'];assert (g=='Q18f')==(n==0)
            family=cases[k][1]
            target=targets[k[0]]
            assert target in r['objects']
            if n:
                base=Path('runs')/r['q']['run']
                original=get(base/f'{n}.request.json')
                fork=get(p/f'{n}.request.json')
                same=images(fork)==images(original)
                pair=dict(group=g,key=k,base=base.name,branch=p.name,turn=n,images_equal=same,
                    max_state_delta=r['prefix_max'],exact_physics=r['prefix_max']==0,approved=False)
                if (p/'review.response.json').exists():
                    v=get(p/'review.request.json');ans=get(p/'review.response.json')
                    assert len(v['messages'])==1 and images(v)==images(fork)[-2:] and len(images(v))==2
                    pair.update(reviewer=v['model'],seconds=ans['seconds'],tokens=ans['response'].get('usage',{}).get('total_tokens') if isinstance(ans['response'],dict) else None,status=ans['status'])
                print(json.dumps(pair),file=c)
            for j in range(n,len(e['requests'])):
                src=p/('actor.sent.json' if n and j==n and (p/'actor.sent.json').exists() else f'{j}.request.json')
                answer=p/f'{j}.response.json';d=get(src)
                ident=hashlib.sha256((r['run']+':'+str(j)).encode()).hexdigest()
                assert ident not in seen;seen.add(ident)
                calls=[t for t in e['calls'] if t['i']==j]
                print(json.dumps(dict(id=ident,family=family,split='development',turn=j,
                    input=str(src),output=str(answer),images=images(d),tools=[t['tool'] for t in calls],
                    input_sha=hashlib.sha256(src.read_bytes()).hexdigest(),approved=False)),file=a)
                motions=[m for m in r['motion'] if m['request']==j]
                flags=[]
                if 'error' in get(answer):flags.append('service_error')
                for t in calls:
                    z=t['result']
                    if not t['schema'] or 'error' in z:flags.append('invalid_or_rejected')
                    if 'options' in z and not z['options']:flags.append('empty_preview')
                for m in motions:
                    if m['status']!='motion_completed':flags.append('interrupted')
                    if m['name']=='execute_grasp_attempt':
                        flags.append('target_up' if target in m['raised'] else 'other_up' if m['raised'] else 'no_clear_lift')
                if j==len(e['requests'])-1:flags.append('terminal_review')
                print(json.dumps(dict(id=ident,group=g,key=k,turn=j,flags=flags,physical=motions,
                    end_predicate=r['official'],terminal=r['termination'],approved=False)),file=b)
if __name__=='__main__':emit(*sys.argv[1:])
