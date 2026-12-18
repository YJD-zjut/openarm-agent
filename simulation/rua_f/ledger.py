"""Offline FM-01 reconciliation. Never import model, controller or simulation."""
import base64,hashlib,json,sys
from pathlib import Path
if not __debug__:raise RuntimeError('assertions needed')


def read(f):return json.loads(f.read_bytes())
def digest(b):return hashlib.sha256(b).hexdigest()


def ledger(root):
    pool={}
    for f in root.glob('bridge*/*.wire'):
        r=read(f.with_suffix('.response'))
        assert r['bridge_request_id']==f.stem and f.stem not in pool
        pool[f.stem]=(read(f),r)
    results={}
    tags=sorted(f.stem for f in root.glob('[ABCHV][0-9][0-9].log'))+['R1']
    for tag in tags:
        p=root/tag if tag in ('V01','R1') else root/'runs'/(root/(tag+'.log')).read_text().splitlines()[0].split()[-1]
        result=results[tag]=dict(folder=p.name)
        if (p/'registration.json').exists():result['version']=read(p/'registration.json')['code']
        if (p/'events.json').exists():
            e=read(p/'events.json')
            result.update(termination=e['termination'],tools=[c['tool'] for c in e['calls']],
                wall=e['wall_s'],sim=e['sim_s'],tool_s=sum(c['s'] for c in e['calls']))
        if (p/'layers.json').exists():
            result['layers']=read(p/'layers.json')
            result['solves']=read(p/'profile.json')['n']
        if (p/'window.json').exists():
            w=read(p/'window.json')
            result['window']=[w['T1']['t'],w['T2']['t'],w['interrupted']]
        images={digest(f.read_bytes()):f.name for f in (root/'runs').glob('*/*.png')}
        calls=result['wire']=[]
        for req in sorted(p.glob('*.request.json'),key=lambda x:(len(x.name),x.name)):
            w=read(req)
            response=p/req.name.replace('.request.','.response.')
            if response.exists():
                rid=read(response)['bridge_request_id']
            else:
                assert tag in ('A04','A05','H01')
                rid,=[k for k,(x,r) in pool.items() if x==w and (root/'bridge'/(k+'.wire')).exists()]
            wire,r=pool.pop(rid)
            assert wire==w and (not response.exists() or read(response)==r)
            seen=[]
            for m in w['messages']:
                if isinstance(m.get('content'),list):
                    for part in m['content']:
                        if part['type']=='image_url':
                            h=digest(base64.b64decode(part['image_url']['url'].split(',',1)[1]))
                            assert h in images
                            seen.append(h)
            calls.append(dict(file=req.name,id=rid,received=response.exists(),error=r.get('error'),
                              compute=r.get('seconds'),usage=r.get('usage'),images=seen))
        result.update(input=sum((c['usage'] or {}).get('prompt_tokens',0) for c in calls),
                      output=sum((c['usage'] or {}).get('completion_tokens',0) for c in calls),
                      model_s=sum(c['compute'] or 0 for c in calls))
    assert not pool,list(pool)
    return results


if __name__=='__main__':
    print(json.dumps(ledger(Path(sys.argv[1])),indent=2,allow_nan=False))
