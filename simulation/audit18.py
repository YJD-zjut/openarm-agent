"""Only in isolated LIBERO evaluator after collection."""
from oracle13 import *
def rows(p):return list(map(json.loads,p.read_text().splitlines()))
def compare(e,pair):
    a,b=[Path('runs')/pair[k] for k in ['source','run']]
    x,y=[rows(p/'evaluation/trace.jsonl') for p in (a,b)]
    n=pair['prefix']
    err=max(float(abs(np.array(i['state'])-j['state']).max()) for i,j in zip(x[:n],y[:n]))
    assert len(y)>=n and len(x)>=n
    path,alt=[rows(p/'route.jsonl')[0] for p in (a,b)]
    end_err=float(np.linalg.norm(np.subtract(path['end'],alt['end'])))
    data=dict(key=pair['key'],source=a.name,branch=b.name,prefix=n,max_err=err,end_err=end_err,
              paired=err==0 and end_err==0,length_mm=1000*float(np.linalg.norm(np.subtract(path['start'],path['end']))))
    for name,folder,trace in [('P',a,x),('M',b,y)]:
        res=report(e,folder)
        assert res['official']==res['logged']
        shifts={k:v['shift_mm'] for k,v in res['objects'].items() if k!='butter_1'}
        data[name]=dict(steps=len(trace),official=res['official'],last18=sum(t['success'] for t in trace[-18:]),other_mm=max(shifts.values()),shifts=shifts)
    return data
if __name__=='__main__':
    env=OffScreenRenderEnv(bddl_file_name=str(Path(get_libero_path('bddl_files'))/(TASKS['D']+'.bddl')),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        env.seed(101);env.reset()
        with open('runs/pairs18.jsonl','x') as f:
            for pair in rows(Path('runs/M18/pairs.jsonl')):
                print(json.dumps(compare(env,pair)),file=f)
    finally:env.close()
    # Independent identity and lift audit for the final D4 box only.
    probe=Path('runs')/json.loads(Path('runs/probe18.json').read_text())['run']
    e=OffScreenRenderEnv(bddl_file_name=str(Path(get_libero_path('bddl_files'))/(TASKS['D']+'.bddl')),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        e.seed(101);e.reset()
        with open('runs/probe18.audit.json','x') as f:json.dump(report(e,probe),f)
    finally:e.close()
