"""Offline generation only. No dispatch."""
import json,hashlib,os,sys,subprocess,time
from pathlib import Path
from transformers import AutoProcessor
old,model,out=map(Path,sys.argv[1:4]);proc=AutoProcessor.from_pretrained(model,local_files_only=True)
read=lambda p:json.loads(p.read_text())
def n(s):return len(proc.tokenizer.encode(s,add_special_tokens=False))
with subprocess.Popen([sys.executable,'-Bu',str(Path(__file__).with_name('nativeA3.py')),str(model),'cuda'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as w:
 assert json.loads(w.stdout.readline())['ready']
 for arm in sys.argv[4:]:
  r=old/arm/'a21/simulation/runs'
  for key in ('P72','J73','J74','P75'):
   p=r/read(r/'QA18f'/key/'run.json')['run'];req=(p/'1.request.json').read_text();orig=read(p/'1.response.json')
   sid=read(p/'events.json')['calls'][0]['result']['snapshot_id']
   assert len(sid)==32 and req.count(sid)==1
   prompt=orig['template'];length=n(prompt);ids={'original':sid}
   for i in range(512):
    alt=hashlib.sha256(f'{arm}/{key}/{i}'.encode()).hexdigest()[:32]
    same=n(prompt.replace(sid,alt))==length
    if same and 'same1' not in ids:ids['same1']=alt
    elif same:ids.setdefault('same2',alt)
    else:ids.setdefault('other',alt)
    if len(ids)==4:break
   for typ,new in ids.items():
    t=time.monotonic();raw=req.replace(sid,new)
    w.stdin.write(json.dumps(json.loads(raw))+'\n');w.stdin.flush()
    z=json.loads(w.stdout.readline())
    assert z['template']==prompt.replace(sid,new)
    delta=z['usage']['prompt_tokens']-orig['usage']['prompt_tokens']
    assert (delta==0)==(typ!='other')
    def args(u):
     c=u.get('choices',[{'message':{}}])[0]['message'].get('tool_calls',[])
     if not c:return None,{}
     f=c[0]['function'];return f['name'],json.loads(f['arguments'])
    name,a=args(z);ref,b=args(orig)
    rec=dict(arm=arm,key=key,kind=typ,original=sid,replacement=new,delta=delta,tool=name,ref_ok=a.get('snapshot_id')==new,box=a.get('box'),same_box=a.get('box')==b.get('box'),same_tokens=z['token_ids']==orig['token_ids'],same_call=name==ref and json.loads(json.dumps(a).replace(new,sid))==b,usage=z['usage'],seconds=time.monotonic()-t)
    (out/f'{arm}-{key}-{typ}.json').write_text(json.dumps(dict(record=rec,response=z)))
    print(json.dumps(rec),flush=True)
 w.stdin.close();assert w.wait()==0
