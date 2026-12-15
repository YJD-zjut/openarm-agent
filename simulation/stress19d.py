from fork19d import *
rows=[json.loads(l) for l in (B/'reviews.jsonl').read_text().splitlines()]
for k in sys.argv[1:]:
 if k.startswith('J'):
  r,=[z for z in rows if z['mode']=='CT' and z['k']==k and not z['blank']]
  resume(k,'DX',r['advice'])
 resume(k,'DZ',None)
