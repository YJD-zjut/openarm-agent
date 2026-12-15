from adapter19a import *
import collections
C=D.parent/'v19c'
mode=sys.argv[1];name=mode=='name'
assert mode in ('name','bind','wide')
t=time.monotonic()
rows=load(D.parent/'v18p/audit.jsonl')
train=[];test=[];seen=set()
for r in rows:
 if r.get('item') not in ('chocolate_pudding_1','cream_cheese_1'):continue
 if r['layout'] in seen:continue
 if r['layout'][:7] in ('9300ebe','c74867f') and r['state'][:7] not in ('7687526','9968ee0'):continue
 seen.add(r['layout'])
 (train if r['state'][:7] in ('7687526','9968ee0') else test).append(r)
assert len(train)==2 and len(test)==5
net=AutoModelForImageTextToText.from_pretrained(path,dtype=torch.float32,local_files_only=True,attn_implementation='eager')
targets=r'.*language_model\.layers\.\d+\.self_attn\.('+('q_proj|k_proj|v_proj|o_proj' if mode=='wide' else 'q_proj|v_proj')+')'
net=get_peft_model(net,LoraConfig(r=4,lora_alpha=8,target_modules=targets,lora_dropout=0.0,bias='none'))
params=[p for p in net.parameters() if p.requires_grad];print('params',sum(p.numel() for p in params))
opt=torch.optim.AdamW(params,lr=3e-4,weight_decay=0)
abc=[proc.tokenizer.encode(c,add_special_tokens=False)[0] for c in 'ABC']
def jobs(rs,kind):
 for r in rs:
  buf=(Path('runs')/r['run']/r['files'][-1]).read_bytes()
  assert hashlib.sha256(buf).hexdigest()==r['images'][-1]
  im=Image.open(io.BytesIO(buf)).convert('RGB')
  if kind=='blank':im=Image.new('RGB',im.size,(127,127,127))
  for i,goal in enumerate(['chocolate pudding','cream cheese']):
   ans=int(r['item']=='cream_cheese_1')
   if not name:ans=int(i!=ans)
   options=['chocolate pudding','cream cheese'] if name else ['match','mismatch']
   if kind=='reverse':options.reverse();ans=1-ans
   q='Post-grasp wrist camera. '+('Which product is held?' if name else 'Is the held item the '+goal+'?')
   if kind in ('blank','fresh'):q='Current wrist view. '+q.split('. ',1)[1]
   q+=' A '+options[0]+', B '+options[1]+(', C insufficient visual evidence' if kind in ('blank','fresh') else '')+'. Reply one letter.'
   if kind=='blank':ans=2
   msg=[dict(role='user',content=[dict(type='image'),dict(type='text',text=q)])]
   s=proc.apply_chat_template(msg,tokenize=False,add_generation_prompt=True,enable_thinking=False)
   x=proc(text=[s],images=[im],return_tensors='pt')
   yield x,dict(state=r['state'],layout=r['layout'],kind=kind,q=q,ans=ans)
fit=list(jobs(train,'default'))
out=(C/(mode+'.jsonl')).open('x')
@torch.no_grad()
def evaluate(step):
 net.eval()
 for split,rs in [('fit',train),('transfer',test)]:
  for k in (['default'] if split=='fit' else ['default','reverse','fresh','blank']):
   for j,(x,m) in enumerate(jobs(rs,k)):
    if name and j%2:continue
    z=net(**x,use_cache=False,logits_to_keep=1).logits[0,-1]
    v=z[abc[:3 if k in ('fresh','blank') else 2]]
    print(json.dumps(dict(**m,step=step,split=split,logits=v.tolist(),raw=proc.tokenizer.decode([int(z.argmax())]),pred=int(v.argmax()),elapsed=time.monotonic()-t)),file=out,flush=True)
evaluate(0)
net.train()
for i in range(16):
 opt.zero_grad(set_to_none=True);total=0
 for x,m in fit:
  z=net(**x,use_cache=False,logits_to_keep=1).logits[0]
  loss=torch.nn.functional.cross_entropy(z,torch.tensor([abc[m['ans']]]))/4
  loss.backward();total+=loss.item()
 norm=torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True)
 opt.step()
 print('step',i+1,total,float(norm),time.monotonic()-t,flush=True)
net.save_pretrained(C/mode,save_embedding_layers=False)
evaluate(16)
