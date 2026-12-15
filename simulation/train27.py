import json,time,sys,hashlib
from pathlib import Path
from PIL import Image
import torch,transformers,peft
from transformers import AutoProcessor,AutoModelForImageTextToText
from peft import LoraConfig,get_peft_model
t=time.monotonic()
mode=sys.argv[1]
assert mode in ('paired','cross')
torch.manual_seed(19)
path=Path('../../v19a/model')
print(mode,torch.__version__,transformers.__version__,peft.__version__)
proc=AutoProcessor.from_pretrained(path,local_files_only=True)
net=AutoModelForImageTextToText.from_pretrained(path,dtype=torch.float32,local_files_only=True,attn_implementation='eager')
net=get_peft_model(net,LoraConfig(r=4,lora_alpha=8,target_modules=r'.*language_model\.layers\.\d+\.self_attn\.(q_proj|k_proj|v_proj|o_proj)',lora_dropout=0.,bias='none'))
params=[p for p in net.parameters() if p.requires_grad]
opt=torch.optim.AdamW(params,lr=3e-4,weight_decay=0)
ab=[proc.tokenizer.encode(c,add_special_tokens=False)[0] for c in 'AB']
fit=json.load(open('runs/fit.json'))
train=range(2502,2518)
test=range(3200,3216)
def answer(i,g):
 a=[fit[str(i)+s]['lift'] for s in 'LR']
 assert sorted(a)==[[0],[1]]
 return a.index([g])
def sample(i,g,rev=False):
 im=Image.open(f'runs/cross14/{i}/far.png').convert('RGB')
 pic=Image.new('RGB',(176,110))
 for j,c in enumerate((144,240)):pic.paste(im.crop((c-22,165,c+22,220)).resize((88,110)),(88*j,0))
 names=['alphabet soup','tomato sauce']
 opts=['left','right']
 q='Which can is on the left?' if g==2 else 'Which side should the robot grasp to lift the '+names[g]+'?'
 a=(names if g==2 else opts)[::-1 if rev else 1]
 q+=' A '+a[0]+', B '+a[1]+'. Reply one letter.'
 msg=[dict(role='user',content=[dict(type='image'),dict(type='text',text=q)])]
 s=proc.apply_chat_template(msg,tokenize=False,add_generation_prompt=True,enable_thinking=False)
 return proc(text=[s],images=[pic],return_tensors='pt')
def forward(x):return net(**x,use_cache=False,logits_to_keep=1).logits[0,-1]
@torch.no_grad()
def evaluate(tag):
 net.eval()
 with open('runs/'+tag+'.jsonl','x') as f:
  for i in [*train,*test]:
   for g in range(3 if tag=='base' and i in test else 2):
    for rev in range(2 if i in test else 1):
     z=forward(sample(i,g,rev))
     print(json.dumps(dict(i=i,g=g,rev=rev,choice=int(z[ab].argmax())^rev,logits=z[ab].tolist(),raw=int(z.argmax()))),file=f,flush=True)
 print(tag,time.monotonic()-t)
if mode=='paired':evaluate('base')
net.train()
for i in train:
 opt.zero_grad(set_to_none=True)
 ids=[i,i if mode=='paired' else 2502+(i-2502+2)%16]
 total=0
 for g,j in enumerate(ids):
  loss=-forward(sample(j,g)).log_softmax(-1)[ab[answer(j,g)]]/2
  loss.backward()
  total+=loss.item()
 norm=torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True)
 opt.step()
 print(ids,total,float(norm),time.monotonic()-t)
net.save_pretrained('runs/'+mode,save_embedding_layers=False)
evaluate(mode)
