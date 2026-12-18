"""Match model-visible tool feedback against original receipt events."""
import json,sys
from pathlib import Path
root=Path(sys.argv[1]);out={}
for name in ('C14-P','C18','C19','C12b-D2'):
 p=root/name;events=[json.loads(l) for l in next(p.glob('?'*32+'.jsonl')).open()]
 receipts={r['call_id']:r['result'] for r in events if r['kind']=='receipt'}
 seen={};unmatched=[];different=[];base_mismatch=[];extra={}
 for f in sorted(p.glob('*.wire.refs'),key=lambda f:int(f.name.split('.')[0])):
  w=json.loads(f.read_text())
  for m in w['messages']:
   if m['role']!='tool':continue
   cid=m['tool_call_id'];v=json.loads(m['content'])
   if cid in seen:continue
   seen[cid]=f.name
   if cid not in receipts:unmatched.append(cid);continue
   if v!=receipts[cid] and v.get('receipt')!=receipts[cid]:different.append(cid)
   delivered=v.get('receipt',v)
   if not isinstance(delivered,dict) or any(delivered.get(k)!=value for k,value in receipts[cid].items()):base_mismatch.append(cid)
   elif set(delivered)-set(receipts[cid]):extra[cid]=sorted(set(delivered)-set(receipts[cid]))
 out[name]=dict(receipt_events=len(receipts),distinct_model_visible_ids=len(seen),unmatched=unmatched,content_differs=different,base_receipt_mismatch=base_mismatch,additive_metadata=extra,unseen_receipt_ids=sorted(set(receipts)-set(seen)),scope='exact feedback delivery identity; not proof of model causal use or correctness')
print(json.dumps(out,indent=2))
