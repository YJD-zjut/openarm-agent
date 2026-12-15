"""Exploratory wording x view control after inspecting images. No training."""
from adapter19a import *
from assess18o import read,run
B=D.parent/'v19d'
net=AutoModelForImageTextToText.from_pretrained(path,dtype=torch.float32,local_files_only=True,attn_implementation='eager')
ids=[proc.tokenizer.encode(c,add_special_tokens=False)[0] for c in 'ABCDEF']
opts=['chocolate pudding','cream cheese','orange juice','basket','other','insufficient visual evidence']
with torch.no_grad(),(B/'views.jsonl').open('x') as f:
 for k in ('P8','P7','J7','J8'):
  p=run('QA',k)
  snap=next(c['result']['fresh_snapshot']['snapshot_id'] for c in read(p/'events.json')['calls'] if c['tool']=='execute_grasp_attempt')
  for view,cams in [('wrist',['robot0_eye_in_hand']),('global',['agentview']),('global then wrist',['agentview','robot0_eye_in_hand'])]:
   for noun in ['product','object']:
    if view=='wrist' and noun=='product':continue
    imgs=[Image.open(p/(snap+c+'.png')).convert('RGB') for c in cams]
    q=f'Current {view} view. Which {noun} is held? '+', '.join(chr(65+i)+' '+v for i,v in enumerate(opts))+'. Reply one letter.'
    s=proc.apply_chat_template([dict(role='user',content=[dict(type='image') for _ in imgs]+[dict(type='text',text=q)])],tokenize=False,add_generation_prompt=True,enable_thinking=False)
    t=time.monotonic()
    x=proc(text=[s],images=imgs,return_tensors='pt')
    z=net(**x,use_cache=False,logits_to_keep=1).logits[0,-1];v=z[ids]
    print(json.dumps(dict(k=k,view=view,noun=noun,q=q,answer=opts[int(v.argmax())],logits=v.tolist(),raw=proc.tokenizer.decode([int(z.argmax())]),elapsed=time.monotonic()-t)),file=f,flush=True)
