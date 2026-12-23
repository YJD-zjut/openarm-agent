"""Read one immutable completed-response prefix; never affect the Agent or budget."""
import collections,hashlib,json,os
from pathlib import Path

def main(root,last):
 p=Path(root);last=int(last);rows=[];groups=collections.defaultdict(list)
 for turn in range(last+1):
  f=p/f'{turn}.response.json';raw=f.read_bytes();r=json.loads(raw)
  for c in r['choices'][0]['message'].get('tool_calls') or []:
   if c['function']['name']!='check_motion':continue
   args=json.loads(c['function']['arguments']);following=p/f'{turn+1}.request.json';received=None
   if following.exists():
    matches=[m for m in json.loads(following.read_bytes())['messages'] if m.get('tool_call_id')==c['id']]
    if len(matches)==1:received=json.loads(matches[0]['content'])
   key=json.dumps(args,sort_keys=True);groups[key].append(turn)
   rows.append(dict(turn=turn,call_id=c['id'],response_sha256=hashlib.sha256(raw).hexdigest(),args=args,actual_next_wire_available=following.exists(),actual_receipt=received))
 report=dict(contributor='Monitor',run=p.name,completed_response_prefix_end=last,query_count=len(rows),exact_argument_groups=[dict(args=json.loads(k),turns=v) for k,v in groups.items()],rows=rows,model_calls=0,physical_integrations=0,online_effect=False,scope='Only already-completed original response prefix and next original request receipt. Repeated query existence does not prove absent reasoning or establish cause; differing snapshot/frame/rotation preserved. No automatic cutoff, tool suppression, hints, retries, success grading or cognitive negative supervision. Not full-trial cost or final outcome.')
 Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(report,indent=2));print('immutable query prefix and actual received feedback grouped without imposing online limits')
if __name__=='__main__':
 import sys
 main(*sys.argv[1:])
