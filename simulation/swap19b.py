"""Supplement only. Keep answer order fixed, reverse image count. Never fit here."""
from adapter19a import *
B=D.parent/'v19b'
meta=json.loads((D/'contrast_index.json').read_text())
data=load(D/'contrast.jsonl')
net=AutoModelForImageTextToText.from_pretrained(path,dtype=torch.float32,local_files_only=True,attn_implementation='eager')
ids=[proc.tokenizer.encode(i,add_special_tokens=False)[0] for i in 'ABC']
for mode in sys.argv[1:]:
 if mode!='base':
  if not isinstance(net,PeftModel):net=PeftModel.from_pretrained(net,B/mode,adapter_name=mode)
  else:net.load_adapter(B/mode,adapter_name=mode)
  net.set_adapter(mode)
 else:assert not isinstance(net,PeftModel)
 net.eval()
 with torch.no_grad(),(B/(mode+'.swap')).open('x') as f:
  for partial in (False,True):
   for m,x in zip(meta,data,strict=True):
    images=x['messages'][0]['content'][:-1]
    c=images[:2]*2 if partial else images[2:]
    text=('Pre-grasp global and wrist views repeated twice; no post-grasp views.' if partial else 'Post-grasp global and wrist views.')+' Target: '+m['target']+'. Is the item now lifted the target? Choose A match, B mismatch, C insufficient evidence. Answer one letter.'
    d=dict(messages=[dict(role='user',content=c+[dict(type='text',text=text)]),dict(role='assistant',content='A')])
    z=batch(d,True)
    logits=net(**z,use_cache=False,logits_to_keep=1).logits[0,-1]
    v=logits[ids];pred=['match','mismatch','unknown'][int(v.argmax())]
    print(json.dumps(dict(key=m['key'],target=m['target'],partial=partial,q=text,pred=pred,logits=v.tolist(),y=m['label'])),file=f,flush=True)
