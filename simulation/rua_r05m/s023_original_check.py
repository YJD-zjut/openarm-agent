"""Independent S023 original physical windows and actual delivered-record audit."""
import hashlib,json,math,os,xml.etree.ElementTree as ET
from pathlib import Path

def main(root):
 p=Path(root)/'raw/3ea5b5f29dc6457da1ac2da141b94318';e=list(map(json.loads,(p/'47eaf2d4ddcf4327a79a49fb36c40df6.jsonl').read_text().splitlines()));a=list(map(json.loads,(p/'evaluation/a11.jsonl').read_text().splitlines()));c=list(map(json.loads,(p/'control/audit.jsonl').read_text().splitlines()))
 follow=next(i for i,x in enumerate(e) if x['kind']=='research_followup');firstkeys={x['execution'] for x in e[:follow] if x['kind']=='dispatch'};secondkeys={x['execution'] for x in e[follow:] if x['kind']=='dispatch'};assert len(firstkeys)==9 and len(secondkeys)==4
 initial=next(x for x in a if x['key'][0]=='init' and x['terminal']);windows=[]
 for body,keys in [(19,firstkeys),(21,secondkeys)]:
  rows=[x for x in a if x['key'][0] in keys];start=initial['objects'][str(body)]['xyz'];held=[x for x in rows if {f[0] for f in x['fingers'] if f[1]==body and f[2]}>={15,17} and not x['objects'][str(body)]['links']];tail=[]
  for x in reversed(rows):
   if set(x['objects'][str(body)]['links'])!={1} or any(f[1]==body for f in x['fingers']):break
   tail.append(x)
  high=next((x for x in held if x['objects'][str(body)]['xyz'][2]-start[2]>.03),None);end=rows[-1]['objects'][str(body)]['xyz'];windows.append(dict(body=body,executions=sorted(keys),max_free_bilateral_rise_m=max((x['objects'][str(body)]['xyz'][2]-start[2] for x in held),default=None),free_bilateral_samples=len(held),final_delta_m=[end[i]-start[i] for i in range(3)],final_y_from_first_high_m=None if high is None else end[1]-high['objects'][str(body)]['xyz'][1],table_no_finger_tail_s=tail[0]['time']-tail[-1]['time'] if tail else 0.))
 assert windows[0]['max_free_bilateral_rise_m']>.081 and windows[0]['final_delta_m'][1]<-.067 and windows[0]['table_no_finger_tail_s']>1.2
 assert windows[1]['free_bilateral_samples']==0 and math.dist(windows[1]['final_delta_m'],[0,0,0])<.001
 last=c[-1]['receipt'];assert last['status']=='interrupted' and last['first']['sample']==[3,8] and last['first']['part']=='palm' and not c[-1]['errors'];rows=[x for x in a if x['key'][0]==last['execution']]
 world=ET.parse(p/'actual.xml').getroot().find('worldbody');bs=[world]+list(world.iter('body'));gs=[(b,g) for b in bs for g in b.findall('geom')];contacts=[]
 for x in rows:
  for q in x['pairs']:
   assert [bs.index(gs[i][0]) for i in q[:2]]==q[2:4]
   if set(q[:2])=={66,119}:contacts.append(dict(index=x['index'],geoms=q[:2],bodies=q[2:4],distance_m=q[4],position_m=q[5]))
 assert contacts[0]['index']==[3,8] and set(contacts[0]['bodies'])=={12,23}
 call=json.loads((p/'156.response').read_text())['choices'][0]['message']['tool_calls'][0];assert call['function']['name']=='execute_plan' and json.loads(call['function']['arguments'])=={'ref':'p39'};receipt=next(x['result'] for x in e if x['kind']=='receipt' and x.get('call_id')==call['id']);received=next(json.loads(m['content']) for m in json.loads((p/'157.wire').read_text())['messages'] if m.get('tool_call_id')==call['id']);assert all(received.get('receipt',received).get(k)==v for k,v in receipt.items())
 lastdispatch=next(i for i in reversed(range(len(e))) if e[i]['kind']=='dispatch');assert not any(x['kind']=='dispatch' for x in e[lastdispatch+1:]);assert e[-1]['locked'] and not e[-1]['unknown']
 delivery=[];current=None
 for x in e:
  if x['kind']=='preflight':current=(x['turn'],x['wire'])
  if x['kind']=='delivery':assert x['accepted_response'] and x['wire']==current[1];delivery.append(current[0])
 assert delivery==list(range(1,159));selected=[]
 for f in sorted(p.glob('*.wire'),key=lambda q:int(q.stem)):
  n=int(f.stem);raw=f.read_bytes();assert next(x['wire'] for x in e if x['kind']=='preflight' and x['turn']==n)==hashlib.sha256(raw).hexdigest();w=json.loads(raw);text=w['messages'][2]['content'];count=0
  if isinstance(text,str) and 'Historical execution boundaries for this goal only.' in text:
   marker='Historical execution boundaries for this goal only. TCP/contact samples, not object identity, current state or task verdict. ';shown,_=json.JSONDecoder().raw_decode(text.split(marker,1)[1]);idx=next(i for i,x in enumerate(e) if x['kind']=='preflight' and x['turn']==n);available={x['result']['execution']:x['result'] for x in e[follow:idx] if x['kind']=='receipt' and x.get('result',{}).get('execution') and x['result'].get('physical_feedback')};assert {x['execution'] for x in shown}<=set(available) and set(available)-{x['execution'] for x in shown}<={last['execution']}
   for x in shown:
    b=x['historical_boundary_only'];s=available[x['execution']]['body'];assert b['sim_s']==s['time'] and b['eef_world_m']==s['eef'] and b['contact_checks']==s['contact_checks']
   count=len(shown)
  selected.append(dict(turn=n,projection_records=count,actual_delivery_record=n in delivery))
 responses=[json.loads((p/f'{i}.response').read_text()) for i in range(1,159)];total=sum(x['usage']['total_tokens'] for x in responses);assert total==2504029;steps=sum(x['receipt']['steps'] for x in c);scans=sum(x['scans'] for x in c);assert steps==185 and scans==4625
 projections=[x for x in e if x['kind']=='task_boundary_projection' and x['selected']];assert len(projections)==87
 out=dict(contributor='Monitor',peer_fixed='bfac10bfe34d9d4fb521595a91238cd7aeb0ed94',physical_windows=windows,first_contact=contacts[0],last_control_receipt=last,actual_interruption_receipt_delivered=True,terminal=e[-1],last_answer=responses[-1]['choices'][0]['message']['content'],root_requests=158,total_tokens=total,physical_steps_including_init=steps,prescan_count=scans,actual_delivery_records=len(delivery),projection_event_count=87,full_selected_wires_independently_checked=selected,model_calls=0,physical_integrations=0,scope='Independent original selected-wire/full-ledger/all-response/a11/control/XML audit, not all87 actual projected payloads, semantic identity of body23, independent external stop measurement or attribution of outcome to projection. 89 now has actual accepted-response delivery record, resolving former prefix cutoff. Preserve first-task physical effects and second-task interruption separately; no cognitive negative supervision or task success from this audit.')
 Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('S023 raw physical/contact/interruption and selected real delivery reconciled')
if __name__=='__main__':
 import sys
 main(sys.argv[1])
