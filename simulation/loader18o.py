"""CPU data path validation only. No model tokenizer or weights. Mask is per message."""
import json,io,base64,sys,hashlib
from pathlib import Path
from PIL import Image
import torch,numpy as np
from torch.utils.data import Dataset,DataLoader
class Examples(Dataset):
 def __init__(self,paths):
  self.index=[]
  for p in paths:
   with p.open('rb') as f:
    while True:
     i=f.tell()
     if not f.readline():break
     self.index.append((p,i))
 def __len__(self):return len(self.index)
 def __getitem__(self,i):
  p,offset=self.index[i]
  with p.open('rb') as f:
   f.seek(offset);d=json.loads(f.readline())
  hist=d['messages'];label=hist[-1]
  assert label['role']=='assistant' and not any('reasoning_content' in m for m in hist)
  pics=[];ids=set();tools={t['function']['name'] for t in d.get('tools',[])}
  for m in hist:
   if m['role']=='tool':assert m['tool_call_id'] in ids
   for c in m.get('tool_calls',[]):
    assert c['function']['name'] in tools
    assert isinstance(json.loads(c['function']['arguments']),dict);ids.add(c['id'])
   if isinstance(m.get('content'),list):
    for v in m['content']:
     if v['type']=='image_url':
      raw=base64.b64decode(v['image_url']['url'].split(',')[1],validate=True)
      im=np.array(Image.open(io.BytesIO(raw)).convert('RGB'))
      pics.append(torch.from_numpy(im).permute(2,0,1))
      v['image_url']['url']='<image>'
  assert pics and (label.get('content') or label.get('tool_calls'))
  return hist,d.get('tools',[]),torch.stack(pics)
def batch(rows):
 n=max(len(r[0]) for r in rows);supervise=torch.zeros((len(rows),n),dtype=torch.bool)
 offsets=[0]
 for i,(h,t,p) in enumerate(rows):
  supervise[i,len(h)-1]=True;offsets.append(offsets[-1]+len(p))
 assert supervise.sum()==len(rows)
 return dict(messages=[r[0] for r in rows],tools=[r[1] for r in rows],rgb=torch.cat([r[2] for r in rows]),offsets=offsets,supervise=supervise)
if __name__=='__main__':
 for d in sys.argv[1:]:
  ds=Examples(sorted(Path(d).glob('*.jsonl')));assert len(ds)
  n=imgs=0
  for b in DataLoader(ds,batch_size=3,collate_fn=batch,num_workers=0):
   assert b['offsets'][-1]==len(b['rgb'])
   n+=int(b['supervise'].sum());imgs+=len(b['rgb'])
  assert n==len(ds)
  print(d,n,imgs,tuple(b['rgb'].shape[1:]))
