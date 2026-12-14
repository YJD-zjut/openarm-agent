"""Post-hoc order check, same images, no feedback or weight changes."""
from verify18m import *
from copy import deepcopy
folder=M/'order';folder.mkdir()
jobs=[(p,i) for p in sorted((M/'verify').glob('*.request.json')) for i in (0,1)]
random.Random(1843).shuffle(jobs)
for p,i in jobs:
 d=json.loads(p.read_text());text=d['messages'][0]['content'][-1]
 v=['match','mismatch']
 if i:v.reverse()
 text['text']=text['text'].replace('match, mismatch or uncertain',f'A ({v[0]}), B ({v[1]}) or C (uncertain)')
 name=folder/(p.name.split('.')[0]+'-'+str(i))
 name.with_suffix('.request.json').write_text(json.dumps(d))
 t=time.monotonic();res=local(d)
 name.with_suffix('.response.json').write_text(json.dumps(dict(response=res,s=time.monotonic()-t)))
 print(name.name,str(res['choices'][0]['message']['content'])[-10:].replace('\n',' '),flush=True)
