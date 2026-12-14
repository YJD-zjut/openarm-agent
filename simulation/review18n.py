from verify18m import *
from paired18d import api
N=Path('../../v18n')
keys=['MBP5','MAJ6','MAP5','MCP5']
def src(key):return R/read(R/(key[:2]+'18f')/key[2:]/'run.json')['run']
def ask(d,path,cloud):
 if cloud:
  d=json.loads(json.dumps(d))
  for m in d['messages']:m.pop('reasoning_content',None)
  d.update(model='gpt-6.3-astra',max_completion_tokens=d.pop('max_tokens'));d.pop('temperature')
 path.with_suffix('.sent.json').write_text(json.dumps(d))
 t=time.monotonic()
 code,r=api('chat/completions',d) if cloud else (200,local(d))
 path.with_suffix('.received.json').write_text(json.dumps(dict(status=code,s=time.monotonic()-t,response=r)))
 if code!=200 or not isinstance(r,dict) or not r.get('choices'):return dict(error=str(code))
 return r
def review(k,m):
 d=dict(model='qwen4',messages=messages(src(k),'orange juice' if k.endswith('J6') else 'chocolate pudding'),temperature=0,max_tokens=1024,reasoning_effort='low')
 r=ask(d,N/(k+m),m=='g')
 if 'choices' not in r:print('error',k,flush=True);return
 a=(r['choices'][0]['message'].get('content') or '').strip().splitlines()
 v=a[-1] if a and a[-1] in ('match','mismatch','uncertain') else 'invalid'
 (N/(k+m+'.txt')).write_text(v)
 print(k,m,v,flush=True)
if __name__=='__main__':
 for k in sys.argv[2:] or keys:review(k,sys.argv[1])
