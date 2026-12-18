"""Self-audit archived calls, physical facts, Core qualification and cost."""
import json,sys
from pathlib import Path
from r02_core_evidence import project
from r02e_audit import inspect,archive,verify,rows
def review(f):
    raw=Path(f.read_text().splitlines()[0])
    dest=Path('r03c_data')/f.name
    if not dest.exists():archive(raw,dest)
    verify(dest)
    (dest/'exit.txt').write_bytes(f.read_bytes())
    errors=[]
    data=inspect(raw,errors=errors)
    data.update(failed_responses=errors,accepted=data["requests"],requests=data["requests"]+len(errors))
    log=next(raw.glob('?'*32+'.jsonl'))
    core=project(log.read_bytes())
    for r in core['records']:
        r['qualification']='historical local observation only' if r['coverage']=='linked' else 'unresolved'
        r['U']=[]
    data['core']=core
    data['plans']=[e for e in rows(log) if e['kind'].startswith('workspace_')]
    data['cost']=[]
    for g in sorted(raw.glob('*.response'),key=lambda x:int(x.stem)):
        r=json.loads(g.read_bytes())
        data['cost'].append(dict(usage=r.get('usage'),timings=r.get('timings'),model=r.get('model')))
    data['stop']=f.read_text().splitlines()[-1][:110]
    data['review']='Scientist only'
    return data

if __name__=='__main__':
    for f in map(Path,sys.argv[1:]):
        x=review(f)
        (Path('r03c_data')/(f.name+'.json')).write_text(json.dumps(x,indent=2))
        print(f.name,x['steps'],x['requests'],x['tokens'],x['verdict'],x['stop'][:35])
