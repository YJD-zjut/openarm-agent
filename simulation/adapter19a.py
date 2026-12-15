"""One CPU adapter step. Never treat this tiny resubstitution test as evaluation."""
from pathlib import Path
import base64,io,json,sys,time,hashlib
from PIL import Image
import torch,transformers,peft
from transformers import AutoProcessor, AutoModelForImageTextToText
from peft import LoraConfig,get_peft_model,PeftModel
D=Path('../../v19a');path=D/'model';stage=sys.argv[1] if __name__=='__main__' else 'import'
torch.manual_seed(19)
print(torch.__version__,transformers.__version__,peft.__version__,stage)
proc=AutoProcessor.from_pretrained(path,local_files_only=True)
print(type(proc).__name__,type(proc.image_processor).__name__)
def batch(d,prompt_only=False):
 msgs=json.loads(json.dumps(d['messages']));pics=[]
 for m in msgs:
  for c in m.get('tool_calls',[]):
   f=c['function']
   if isinstance(f['arguments'],str):f['arguments']=json.loads(f['arguments'])
  if isinstance(m.get('content'),list):
   for c in m['content']:
    if c['type']=='image_url':
     pics.append(Image.open(io.BytesIO(base64.b64decode(c['image_url']['url'].split(',')[1]))).convert('RGB'))
     c.clear();c['type']='image'
 def fmt(messages,prompt):
  s=proc.apply_chat_template(messages,tools=d.get('tools'),add_generation_prompt=prompt,tokenize=False,enable_thinking=False)
  return proc(text=[s],images=pics,return_tensors='pt')
 prompt=fmt(msgs[:-1],True)
 if prompt_only:return prompt
 x=fmt(msgs,False);pre=prompt['input_ids']
 ids=x['input_ids'];start=pre.shape[1]
 assert torch.equal(ids[:,:start],pre)
 end=(ids[0,start:]==proc.tokenizer.convert_tokens_to_ids('<|im_end|>')).nonzero()[0].item()+start
 y=torch.full_like(ids,-100);y[:,start:end+1]=ids[:,start:end+1]
 assert len(pics)==len(x['image_grid_thw']) and (ids==248056).sum()==x['image_grid_thw'].prod(1).sum()//4
 label=proc.tokenizer.decode(ids[0,start:end])
 assert (msgs[-1].get('content') or msgs[-1]['tool_calls'][0]['function']['name']) in label
 return x,y,start
def load(p):return [json.loads(l) for l in p.read_text().splitlines()]
examples=load(D.parent/'v18p/data/readable.jsonl')
if __name__=='__main__':
 if stage=='check':
  for rows in [examples,load(D/'candidate.jsonl'),load(D/'contrast.jsonl')]+[load(D.parent/f'v18{i}/data/tool.jsonl') for i in 'mno']:
   for d in rows:
    x,y,s=batch(d);print(len(x['image_grid_thw']),y.numel(),int((y!=-100).sum()))
  sys.exit()
 assert stage in ('step','reload')
 file=next(path.glob('*.safetensors'))
 with file.open('rb') as f:
  h=hashlib.sha256()
  for b in iter(lambda:f.read(1<<22),b''):h.update(b)
 assert h.hexdigest()=='04b1c301231dd422b8860db31311ab2721511346a32cb1e079c4c4e5f1fe4696'
 t=time.monotonic()
 base=AutoModelForImageTextToText.from_pretrained(path,dtype=torch.float32,local_files_only=True,attn_implementation='eager')
 out=D/'adapter'
 if stage=='step':
  assert not out.exists()
  model=get_peft_model(base,LoraConfig(r=4,lora_alpha=8,target_modules=r'.*language_model\.layers\.\d+\.self_attn\.(q_proj|v_proj)',lora_dropout=0.0,bias='none'))
 else:model=PeftModel.from_pretrained(base,out)
 model.eval()
 x,y,s=batch(examples[0])
 def probe():
  with torch.no_grad():return model(**x,use_cache=False,logits_to_keep=y.shape[1]-s+1).logits.cpu().clone()
 if stage=='step':
  params=[p for n,p in model.named_parameters() if p.requires_grad]
  assert params and all('lora_' in n for n,p in model.named_parameters() if p.requires_grad)
  print('trainable',sum(p.numel() for p in params))
  orig=probe();opt=torch.optim.AdamW(params,lr=0.0001,weight_decay=0)
  model.train()
  loss=model(**x,labels=y,use_cache=False).loss
  assert torch.isfinite(loss)
  loss.backward();norm=torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True)
  assert norm>0
  opt.step();model.eval()
  after=probe();delta=(orig-after).abs().max().item()
  assert delta>0 and torch.isfinite(after).all()
  model.save_pretrained(out,save_embedding_layers=False)
  torch.save(dict(base=orig,adapted=after),D/'reference.pt')
  print('loss grad max_delta',loss.item(),norm.item(),delta)
 else:
  ref=torch.load(D/'reference.pt',weights_only=True)
  a=probe()
  with model.disable_adapter():b=probe()
  for name,z in [('adapted',a),('base',b)]:
   print(name,'max_abs_reload_error',float((ref[name]-z).abs().max()))
   torch.testing.assert_close(z,ref[name],rtol=1e-5,atol=1e-5)
  inp=batch(examples[0],prompt_only=True)
  assert torch.equal(inp['input_ids'],x['input_ids'][:,:s])
  with torch.no_grad():result=model.generate(**inp,do_sample=False,max_new_tokens=8)
  print('in_sample_only',proc.tokenizer.decode(result[0,s:]))
 print('elapsed',time.monotonic()-t)
