"""Join raw measured surfaces with the projected centres at measurement time."""
from rua_r04a.signal_review import root, cal, np, json, archive, out

for tag, high in [('R04S151',190),('R04S152',150)]:
    p=root/'r03c_data'/tag
    fs,n,wire,data=archive(p)
    e=list(map(json.loads,next(p.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    steps={x['snapshot_id']:x['state']['steps'] for x in e if x['kind']=='sample'}
    states={round(x['time']*20):x for x in data('a11.jsonl') if x['terminal']}
    def project(step,body):
        pos=states[step]['objects'][str(body)]['xyz']
        v=cal['agentview_K']@np.linalg.solve(cal['agentview_T'],np.r_[pos,1])[:3]
        return (v[:2]/v[2]).round(2).tolist()
    rows=[]
    for x in e:
        if x['kind']!='metric':continue
        r=x['result']
        q=r['query']
        k=steps[q['snapshot_id']]
        assert abs(k/20-r['measured_sim_s'])<1e-7
        rows.append(dict(step=k,query=q,z=r['world_m'][2],cube=project(k,19),cue=project(k,21)))
    last=max(states)
    print(tag,len(rows),'initial/final cube',project(10,19),project(last,19),
          'post-lift', [r for r in rows if r['step']>=high])
    print('end samples', [s for s,k in steps.items() if k==last])
    print('close gaps',[(k,round(s['gap']*1000,2)) for k,s in states.items() if 'gap' in s])
    (out/(tag+'-metric.json')).write_text(json.dumps(rows,indent=2))
