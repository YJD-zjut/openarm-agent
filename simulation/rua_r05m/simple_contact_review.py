"""Independent original simple-scene contact, delivery and opportunity review."""
import hashlib,json,os
from pathlib import Path

def main(root):
 p=Path(root)/'raw/e805fa5ccd6443718a91c32fd80df1d6'
 events=[json.loads(s) for s in next(p.glob('?'*32+'.jsonl')).read_text().splitlines()]
 rows=[json.loads(s) for s in (p/'evaluation/a11.jsonl').read_text().splitlines()]
 control=[json.loads(s) for s in (p/'control/audit.jsonl').read_text().splitlines()]
 first=next(x for x in rows if x.get('error'));last=control[-1]['receipt']
 assert first['index']==[29,5] and first['fingers']==[[16,19,True]] and first['action']=='move'
 assert first['error']=='unexpected contact' and last['status']=='unknown' and last['stop_confirmed'] is None
 assert last['first']['sample']==first['index'] and len(control)==2
 assert first['objects']['19']['links']==[1]*4
 pair=next(x for x in first['pairs'] if set(x[2:4])=={16,19})
 assert pair[6][2]>.999 and abs(pair[5][2]-.052)<.001
 init=next(x for x in rows if x['key'][0]=='init' and x['terminal'])
 lifts={b:max(x['objects'][b]['xyz'][2]-init['objects'][b]['xyz'][2] for x in rows) for b in ('19','21')}
 assert all(v<.003 for v in lifts.values())
 assert sum(x['receipt']['steps'] for x in control)==39
 assert sum(x['scans'] for x in control)==975
 pre={x['turn']:x['wire'] for x in events if x['kind']=='preflight'}
 delivered={x['wire'] for x in events if x['kind']=='delivery' and x['accepted_response']}
 costs=[];calls=[];unknown_visible=[]
 for i in range(1,11):
  f=p/f'{i}.wire';sha=hashlib.sha256(f.read_bytes()).hexdigest();assert sha==pre[i] and sha in delivered
  w=json.loads(f.read_bytes());r=json.loads((p/f'{i}.response').read_bytes());costs.append(r['usage']['total_tokens'])
  calls.extend(x['function']['name'] for x in r['choices'][0]['message'].get('tool_calls') or [])
  for m in w['messages']:
   if m['role']=='tool' and last['execution'] in m['content']:
    value=json.loads(m['content'])
    if 'unknown' in m['content']:unknown_visible.append(dict(turn=i,call_id=m['tool_call_id'],feedback=value))
 assert unknown_visible and sum(costs)==106708
 follow=next(i for i,x in enumerate(events) if x['kind']=='research_followup')
 assert not any(x['kind']=='dispatch' for x in events[follow:])
 assert events[-1]['locked'] and events[-1]['unknown']
 result=dict(contributor='Monitor',peer_fixed='3f43abd3',run=p.name,first_contact=dict(time=first['time'],index=first['index'],fingers=first['fingers'],pair=pair,error=first['error']),last_receipt=last,max_object_rise_m=lifts,steps_including_initialization=39,prescan_count=975,requests=10,total_tokens=sum(costs),selected_tools=calls,unknown_visible=unknown_visible,second_task_no_dispatch=True,terminal=events[-1],language_requests=0,physical_integrations=0,scope='Actual original records and all ten requests/responses, not peer checker or new simulation. Single upper-surface approach contact is neither proof of harmless contact nor unique model error. Unknown retained, later blue task lacks legal execution opportunity. No task score change, contact waiver, replay or learning qualification.')
 Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(result,indent=2));print('S026 original approach contact, delivered unknown, and absent second-task dispatch reconciled')
if __name__=='__main__':
 import sys
 main(sys.argv[1])
