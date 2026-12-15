from adapter19a import *
from assess18o import read,run
B=D.parent/'v19d'
net=AutoModelForImageTextToText.from_pretrained(path,dtype=torch.float32,local_files_only=True,attn_implementation='eager')
ids=[proc.tokenizer.encode(c,add_special_tokens=False)[0] for c in 'ABCDEF']
def frame(k):
 p=run('QA',k)
 g=next(c['result'] for c in read(p/'events.json')['calls'] if c['tool']=='execute_grasp_attempt')
 return p/(g['fresh_snapshot']['snapshot_id']+'robot0_eye_in_hand.png')
with torch.no_grad(),(B/'reviews.jsonl').open('x') as f:
 for adapted in (False,True):
  if adapted:net=PeftModel.from_pretrained(net,D.parent/'v19c/name')
  net.eval()
  for mode in (['DT','CT','RT'] if adapted else ['DD','DN','CN','RN']):
   for blank in [False,True]:
    for k in ('P7','P8','J7','J8'):
     t=time.monotonic();p=frame(k)
     im=Image.open(p).convert('RGB')
     if blank:im=Image.new('RGB',im.size,(127,127,127))
     goal='chocolate pudding' if k[0]=='P' else 'orange juice'
     options=['chocolate pudding','cream cheese']
     if mode[0]=='R':options.reverse()
     if mode[0]=='D':options+=['orange juice','basket','other']
     direct=mode=='DD'
     if direct:options=['match','mismatch']
     options.append('insufficient visual evidence')
     q='Current wrist view. '+('Is the held item the '+goal+'?' if direct else 'Which product is held?')+' '+', '.join(chr(65+i)+' '+v for i,v in enumerate(options))+'. Reply one letter.'
     s=proc.apply_chat_template([dict(role='user',content=[dict(type='image'),dict(type='text',text=q)])],tokenize=False,add_generation_prompt=True,enable_thinking=False)
     x=proc(text=[s],images=[im],return_tensors='pt')
     z=net(**x,use_cache=False,logits_to_keep=1).logits[0,-1];v=z[ids[:len(options)]]
     a=options[int(v.argmax())]
     advice='uncertain' if a in ('other','insufficient visual evidence') else a if direct else 'match' if a==goal else 'mismatch'
     print(json.dumps(dict(mode=mode,k=k,blank=blank,q=q,answer=a,advice=advice,raw=proc.tokenizer.decode([int(z.argmax())]),logits=v.tolist(),elapsed=time.monotonic()-t,source=str(p),sha=hashlib.sha256(p.read_bytes()).hexdigest())),file=f,flush=True)
