"""Exploratory paired intervention. The provisional claim is synthetic, not supervision."""
from compare18l import *
rep=out.parent/'prior';rep.mkdir()
items=[(d,v) for d in sorted(out.iterdir()) for v in ['confirm','recover','unknown']]
random.Random(183).shuffle(items)
for d,v in items:
 req=read(d/'input.json');c=req['messages'][0]['content']
 c[-1]['text']='An earlier unverified provisional judgment was '+v+'. Reassess using current evidence. '+c[-1]['text']
 name=rep/(d.name+'-'+v)
 name.with_suffix('.request.json').write_text(json.dumps(req))
 t=time.monotonic();res=local(req)
 name.with_suffix('.response.json').write_text(json.dumps(dict(response=res,s=time.monotonic()-t)))
 print(d.name,v,str(res['choices'][0]['message']['content'])[:30],flush=True)
