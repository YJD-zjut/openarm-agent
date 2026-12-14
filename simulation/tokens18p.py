"""Official compatibility template, fixed 384 stills. Token/patch test only."""
from pairs18p import *
from jinja2.sandbox import ImmutableSandboxedEnvironment
from tokenizers import Tokenizer
import torch,io,numpy as np
from PIL import Image
torch.set_num_threads(2)
def fail(s):raise ValueError(s)
env=ImmutableSandboxedEnvironment(trim_blocks=True,lstrip_blocks=True)
env.globals['raise_exception']=fail
env.filters['tojson']=lambda v,**kw:json.dumps(v,ensure_ascii=False,**kw)
M=D/'model/tokenizer-compat'
s=(M/'chat_template.jinja').read_text()
for t in ['generation','endgeneration']:s=s.replace('{%- '+t+' -%}',"{%- set unused = 0 -%}")
tmpl=env.from_string(s)
tok=Tokenizer.from_file(str(M/'tokenizer.json'))
pad='<|image_pad|>';image_id=tok.token_to_id(pad);assert image_id==248056
def build(x):
 msgs=x['messages'];pics=[]
 for m in msgs:
  for c in m.get('tool_calls',[]):
   a=c['function']['arguments']
   if isinstance(a,str):c['function']['arguments']=json.loads(a)
  if isinstance(m.get('content'),list):
   for v in m['content']:
    if v['type']!='image_url':continue
    img=Image.open(io.BytesIO(base64.b64decode(v['image_url']['url'].split(',')[1]))).convert('RGB')
    assert img.size==(384,384)
    a=torch.from_numpy(np.array(img)).float()/127.5-1
    pics.append(a.reshape(12,2,16,12,2,16,3).permute(0,3,1,4,6,2,5).unsqueeze(5).expand(-1,-1,-1,-1,-1,2,-1,-1).reshape(576,1536))
 assert pics and msgs[-1]['role']=='assistant'
 def fmt(hist,gen):
  z=tmpl.render(messages=hist,tools=x.get('tools',[]),add_generation_prompt=gen,reasoning_effort='off')
  assert z.count(pad)==len(pics)
  return tok.encode(z.replace(pad,pad*144),add_special_tokens=False).ids
 pre=fmt(msgs[:-1],True);full=fmt(msgs,False)
 assert full[:len(pre)]==pre and full.count(image_id)==len(pics)*144
 end=full.index(tok.token_to_id('<|im_end|>'),len(pre))
 ids=torch.tensor(full);labels=torch.full_like(ids,-100)
 labels[len(pre):end+1]=ids[len(pre):end+1]
 assert end>len(pre) and (labels[ids==image_id]==-100).all() and len(ids)<=32768
 if msgs[-1].get('content'):assert tok.decode(full[len(pre):end])==msgs[-1]['content']
 else:assert msgs[-1]['tool_calls'][0]['function']['name'] in tok.decode(full[len(pre):end])
 return ids,labels,torch.cat(pics)
for f in [D/'data/pairs.jsonl',D/'data/readable.jsonl']+[D.parent/('v18'+n)/'data/tool.jsonl' for n in 'mno']:
 sizes=[]
 for line in f.open():
  ids,y,px=build(json.loads(line));sizes.append((len(ids),int((y!=-100).sum()),len(px)//576))
 print(f,len(sizes),np.max(sizes,axis=0),np.sum(sizes,axis=0))
