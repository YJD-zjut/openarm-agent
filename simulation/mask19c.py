"""Secondary fixed image-window sensitivity, no simulated action labels."""
from adapter19a import *
C=D.parent/'v19c'
net=AutoModelForImageTextToText.from_pretrained(path,dtype=torch.float32,local_files_only=True,attn_implementation='eager')
ids=[proc.tokenizer.encode(c,add_special_tokens=False)[0] for c in 'AB']
rs={r['state']:r for r in load(D.parent/'v18p/audit.jsonl') if 'state' in r}
xs=[x for x in load(C/'name.jsonl') if x['step']==0 and x['kind']=='default' and x['split']=='transfer']
assert len(xs)==5
with torch.no_grad(),(C/'name.mask').open('x') as out:
 for step in (0,16):
  if step:net=PeftModel.from_pretrained(net,C/'name')
  net.eval()
  for row in xs:
   r=rs[row['state']]
   buf=(Path('runs')/r['run']/r['files'][-1]).read_bytes()
   assert hashlib.sha256(buf).hexdigest()==r['images'][-1]
   orig=Image.open(io.BytesIO(buf)).convert('RGB')
   assert orig.size==(384,384)
   rect=(96,158,288,331)
   for kind in ['center','periphery']:
    im=Image.new('RGB',orig.size,(127,127,127))
    if kind=='center':im.paste(orig.crop(rect),rect)
    else:im=orig.copy();im.paste((127,127,127),rect)
    msg=[dict(role='user',content=[dict(type='image'),dict(type='text',text=row['q'])])]
    s=proc.apply_chat_template(msg,tokenize=False,add_generation_prompt=True,enable_thinking=False)
    x=proc(text=[s],images=[im],return_tensors='pt')
    z=net(**x,use_cache=False,logits_to_keep=1).logits[0,-1];v=z[ids]
    d=dict(row,step=step,kind=kind,logits=v.tolist(),pred=int(v.argmax()),raw=proc.tokenizer.decode([int(z.argmax())]))
    d.pop('elapsed')
    print(json.dumps(d),file=out,flush=True)
