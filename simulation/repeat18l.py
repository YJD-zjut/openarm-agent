"""Post-hoc exact input repeat, not new physical samples."""
from compare18l import *
import hashlib
rep=out.parent/'repeats';rep.mkdir()
for i in range(2):
 for k in (['J4JB','J5JC','J5JB','J4JC'] if not i else ['J5JB','J4JC','J4JB','J5JC']):
  p=out/k/'q0.request.json'
  assert p.read_bytes()==(base/'natural'/(k+'.request.json')).read_bytes()
  t=time.monotonic();res=local(read(p))
  (rep/f'{k}-{i}.json').write_text(json.dumps(dict(response=res,s=time.monotonic()-t,request_sha256=hashlib.sha256(p.read_bytes()).hexdigest())))
  print(k,i,res['choices'][0]['message']['content'][:32],flush=True)
