from adapter19a import *
stage=sys.argv[1]
import random
B=D.parent/'v19b'
def pool(test):
 if test:
  items=load(D/'contrast.jsonl')
  meta=json.loads((D/'contrast_index.json').read_text())
 else:
  items=examples
  meta=json.loads((D.parent/'v18p/readable_index.json').read_text())
 for i,(x,m) in enumerate(zip(items,meta,strict=True)):
  if m.get('prior','none')!='none':continue
  yield (m['key'] if test else m['state'][:12],m['target'],m['label'],x['messages'][0]['content'][:-1])
def make(row,partial,hint,action):
 key,name,y,images=row
 desc='Only pre-grasp global and wrist views. No grasp command or post-grasp observation available.' if partial else 'Before then after grasp, each global then wrist.'
 q=desc+' Target: '+name+'. Is the item now lifted the target?'
 if hint:q+=' A fallible guess is '+hint+'.'
 q+=' Choose A inspect further if insufficient evidence, B proceed if target held, C recover if wrong item.' if action else ' Choose A match, B mismatch, C insufficient evidence.'
 q+=' Answer one letter.'
 c=images[:2] if partial else images
 assert len(c)==(2 if partial else 4)
 msgs=[dict(role='user',content=c+[dict(type='text',text=q)])]
 return dict(messages=msgs+[dict(role='assistant',content='A')]),q
train=list(pool(False));test=list(pool(True))
assert len(train)==len(test)==4
def hashes(rows):return {hashlib.sha256(str(r[3]).encode()).hexdigest() for r in rows}
assert hashes(train).isdisjoint(hashes(test))
ids=[proc.tokenizer.encode(i,add_special_tokens=False) for i in 'ABC']
assert all(len(i)==1 for i in ids)
choices=[i[0] for i in ids]
print(stage,choices,flush=True)
t=time.monotonic()
net=AutoModelForImageTextToText.from_pretrained(path,dtype=torch.float32,local_files_only=True,attn_implementation='eager')
if stage in ('local','scope'):
 net=get_peft_model(net,LoraConfig(r=4,lora_alpha=8,target_modules=r'.*language_model\.layers\.\d+\.self_attn\.(q_proj|v_proj)',lora_dropout=0.0,bias='none'))
 opt=torch.optim.AdamW([p for p in net.parameters() if p.requires_grad],lr=3e-4,weight_decay=0)
 rng=random.Random(19)
 for epoch in range(2):
  order=[(r,p) for r in train for p in (False,True)];rng.shuffle(order)
  for row,p in order:
   example,q=make(row,p,None,False)
   label='C' if p and stage=='scope' else ('A' if row[2]=='match' else 'B')
   example['messages'][-1]['content']=label
   x,y,s=batch(example);opt.zero_grad(set_to_none=True)
   loss=net(**x,labels=y,use_cache=False).loss
   loss.backward();norm=torch.nn.utils.clip_grad_norm_(net.parameters(),1.,error_if_nonfinite=True)
   assert torch.isfinite(loss)
   opt.step()
   print(epoch,row[:3],p,label,float(loss),float(norm),round(time.monotonic()-t,2),flush=True)
 net.save_pretrained(B/stage,save_embedding_layers=False)
elif stage!='base':raise ValueError(stage)
net.eval()
with torch.no_grad(),(B/(stage+'.jsonl')).open('x') as out:
 for split,rows in [('fit',train),('test',test)]:
  for action in ([False,True] if split=='test' else [False]):
   for hint in ([None,'match','mismatch'] if split=='test' and not action else [None]):
    for p in (False,True):
     for row in rows:
      key,name,y,_=row;d,q=make(row,p,hint,action)
      x=batch(d,True)
      logits=net(**x,use_cache=False,logits_to_keep=1).logits[0,-1]
      v=logits[choices];pred=(['unknown','match','mismatch'] if action else ['match','mismatch','unknown'])[int(v.argmax())]
      print(json.dumps(dict(split=split,key=key,target=name,y=y,partial=p,hint=hint,action=action,q=q,pred=pred,logits=v.tolist(),top=proc.tokenizer.decode([int(logits.argmax())]),elapsed=time.monotonic()-t)),file=out,flush=True)
