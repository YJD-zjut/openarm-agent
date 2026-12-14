"""Offline prefix audit, goal persistence at recorded end, and intervention usage."""
from stats17b import *
old='45591f5d5a534ffc83951a94389b9c5b'
groups=['A017c','A117c','P17c','matchedP17c','matchedA117c','late17c']
def trace(k):return lines(R/k/'evaluation/trace.jsonl')
def analyze():
    out={}
    orig=trace(old)
    entries=[('old','D31',old),('probe','D31',lines(R/'probe17c.jsonl')[0]['run'])]
    for g in groups:
        for r in lines(R/(g+'.audit.jsonl')):
            entries.append((g,r['key'],r['run']))
    for g,k,r in entries:
        f=R/r
        tr=trace(r)
        steps=0
        for x in reversed(tr):
            if not x['success']:break
            steps+=1
        z=dict(run=r,steps=len(tr),last=tr[-1]['success'],terminal_true_steps=steps)
        if k=='D31':
            z['prefix_max_abs']=max(abs(a-b) for x,y in zip(orig[:99],tr[:99]) for a,b in zip(x['state'],y['state']))
            z['prefix_length']=min(99,len(tr))
        if g!='probe':
            ev=read(f/'events.json')
            args=[]
            for i in range(len(ev['requests'])):
                raw=read(f/f'{i}.response.json')
                if not raw.get('choices'):continue
                for t in raw['choices'][0]['message'].get('tool_calls') or []:
                    if t['function']['name']=='place_on_support':args.append(json.loads(t['function']['arguments']))
            z.update(termination=ev['termination'],placements=args,via_requests=sum(bool(a.get('via_world_m')) for a in args))
        if (f/'route.jsonl').exists():z['routes']=lines(f/'route.jsonl')
        out[g+'_'+k]=z
        print(g,k,len(tr),steps,z.get('via_requests'),z.get('prefix_max_abs'))
    (R/'review17c.json').write_text(json.dumps(out,indent=2))
if __name__=='__main__':analyze()
