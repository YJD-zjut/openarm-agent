"""Independent original two-task S024 effects, contact, wire and cost reconciliation."""
import hashlib,json,math,os,xml.etree.ElementTree as ET
from pathlib import Path

def main(root):
 p=Path(root)/'raw/a7ffc51b554c45a5be01bbd308611ceb';e=list(map(json.loads,(p/'17e346f949be4f35ab077baa8db53d2c.jsonl').read_text().splitlines()));a=list(map(json.loads,(p/'evaluation/a11.jsonl').read_text().splitlines()));controls=list(map(json.loads,(p/'control/audit.jsonl').read_text().splitlines()));follow=next(i for i,x in enumerate(e) if x['kind']=='research_followup');init=next(x for x in a if x['key'][0]=='init' and x['terminal']);windows=[]
 for body,events in [(19,e[:follow]),(21,e[follow:])]:
  keys={x['execution'] for x in events if x['kind']=='dispatch'};rows=[x for x in a if x['key'][0] in keys];initial=init['objects'][str(body)]['xyz'];held=[x for x in rows if {f[0] for f in x['fingers'] if f[1]==body and f[2]}>={15,17} and not x['objects'][str(body)]['links']];assert held
  high=next(x for x in held if x['objects'][str(body)]['xyz'][2]-initial[2]>.03);last=rows[-1]['objects'][str(body)];tail=[]
  for x in reversed(rows):
   if set(x['objects'][str(body)]['links'])!={1} or any(f[1]==body for f in x['fingers']):break
   tail.append(x)
  windows.append(dict(body=body,executions=sorted(keys),max_free_bilateral_rise_m=max(x['objects'][str(body)]['xyz'][2]-initial[2] for x in held),bilateral_free_samples=len(held),final_delta_m=[last['xyz'][i]-initial[i] for i in range(3)],final_y_from_first_high_m=last['xyz'][1]-high['objects'][str(body)]['xyz'][1],table_without_finger_tail_s=tail[0]['time']-tail[-1]['time'] if tail else 0.,last_object=last,final_finger_samples=rows[-1]['fingers']))
 assert windows[0]['max_free_bilateral_rise_m']>.062 and windows[0]['final_delta_m'][1]<-.059 and windows[0]['table_without_finger_tail_s']>1.6
 assert windows[1]['max_free_bilateral_rise_m']>.070 and windows[1]['final_delta_m'][1]>.077 and windows[1]['table_without_finger_tail_s']==0
 last=controls[-1]['receipt'];assert last['status']=='unknown' and last['first']['sample']==[6,19] and last['first']['reason']=='payload collision' and last['stop_confirmed'] is None
 world=ET.parse(p/'actual.xml').getroot().find('worldbody');bs=[world]+list(world.iter('body'));gs=[(b,g) for b in bs for g in b.findall('geom')];rr=[x for x in a if x['key'][0]==last['execution']];contacts=[]
 for row in rr:
  for q in row['pairs']:
   assert [bs.index(gs[i][0]) for i in q[:2]]==q[2:4]
   if set(q[2:4])=={19,21}:contacts.append(dict(index=row['index'],geoms=q[:2],body_ids=q[2:4],position_m=q[5],distance_m=q[4]))
 assert contacts and contacts[0]['index']==[6,19] and 19 in rr[-1]['objects']['21']['links']
 boundary=next(x for x in reversed(a) if x['key'][0] in set(windows[0]['executions']));origin=boundary['objects']['19']['xyz'];later=[x for x in a if x['key'][0] in set(windows[1]['executions'])];disturbance=max(math.dist(x['objects']['19']['xyz'],origin) for x in later)
 response=json.loads((p/'55.response').read_text());call=response['choices'][0]['message']['tool_calls'][0];assert call['function']['name']=='lower_until_support';args=json.loads(call['function']['arguments']);rec=next(x['result'] for x in e if x['kind']=='receipt' and x.get('call_id')==call['id']);received=next(json.loads(x['content']) for x in json.loads((p/'56.wire').read_text())['messages'] if x.get('tool_call_id')==call['id']);assert rec['status']=='unknown' and all(received.get('receipt',received).get(k)==v for k,v in rec.items());assert received['physical_stop']=='not established'
 last_dispatch=max(i for i,x in enumerate(e) if x['kind']=='dispatch');assert not any(x['kind']=='dispatch' for x in e[last_dispatch+1:]);assert e[-1]['unknown'] and e[-1]['locked']
 costs=[];tools=[]
 for i in range(1,60):
  r=json.loads((p/f'{i}.response').read_text());costs.append(r['usage']);tools.extend(c['function']['name'] for c in r['choices'][0]['message'].get('tool_calls') or [])
 assert sum(x['total_tokens'] for x in costs)==1130543 and 'workspace' not in tools
 # Exact source-held observation input and subsequent accepted-response delivery, not inferred use.
 pre={x['turn']:x['wire'] for x in e if x['kind']=='preflight'};deliver={x['wire'] for x in e if x['kind']=='delivery' and x['accepted_response']};selected=[]
 for f in sorted(p.glob('*.wire'),key=lambda f:int(f.stem)):
  i=int(f.stem);sha=hashlib.sha256(f.read_bytes()).hexdigest();assert sha==pre[i] and sha in deliver
  w=json.loads(f.read_text());selected.append(dict(turn=i,wire_sha256=sha,offered_tools=[t['function']['name'] for t in w['tools']]))
 assert len(pre)==59 and len(deliver)==59
 scans=sum(x['scans'] for x in controls);steps=sum(x['receipt']['steps'] for x in controls);assert scans==steps*25
 table_collision=[q for x in rr for q in x['pairs'] if set(q[2:4])=={1,21}]
 out=dict(contributor='Monitor',peer_fixed='0feb4804785a34234fbe503edc059785a67969f4',physical_windows=windows,first_interobject_contact=contacts[0],contact_sample_indices=[list(x) for x in sorted({tuple(r['index']) for r in contacts})],yellow_displacement_during_second_task_m=disturbance,last_control_receipt=last,blue_table_contacts_during_last_operation=len(table_collision),actual55_tool=call['function']['name'],actual55_args=args,unknown_receipt_delivered_to56=True,selected_original_inputs=selected,requests=59,total_tokens=1130543,physical_steps_including_init=steps,prescan_count=scans,workspace_selected=0,terminal=e[-1],last_answer=json.loads((p/'59.response').read_text())['choices'][0]['message']['content'],model_calls=0,physical_integrations=0,scope='Original full a11/control/ledger/all59responses and selected actual wires; independent per-body temporal effects and interobject contact. Not all-round visual identification, independent pose sensing, dangerous-force assessment, recovery permission, attribution to syntax fix or current-goal projection, full dual-task success or learning eligibility. Known unknown final state retained; no action replay.')
 Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('S024 both real lifts/carries, second-placement interobject contact and unknown independently reconciled')
if __name__=='__main__':
 import sys
 main(sys.argv[1])
