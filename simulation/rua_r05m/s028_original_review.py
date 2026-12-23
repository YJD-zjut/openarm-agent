"""Independent original two-goal effects, partial retreat and rejected read batches."""
import hashlib,json,os
from pathlib import Path

def main(root):
 p=Path(root)/'raw/55dcfd803a3c432dbf9a158cd9d343e1';events=[json.loads(s) for s in next(p.glob('?'*32+'.jsonl')).read_text().splitlines()];rows=[json.loads(s) for s in (p/'evaluation/a11.jsonl').read_text().splitlines()];ctrl=[json.loads(s) for s in (p/'control/audit.jsonl').read_text().splitlines()]
 boundary=next(i for i,x in enumerate(events) if x['kind']=='research_followup');initial=next(x for x in rows if x['key'][0]=='init' and x['terminal']);windows=[]
 for body,subset in ((19,events[:boundary]),(21,events[boundary:])):
  keys={e['execution'] for e in subset if e['kind']=='dispatch'};samples=[x for x in rows if x['key'][0] in keys];origin=initial['objects'][str(body)]['xyz'];held=[x for x in samples if {f[0] for f in x['fingers'] if f[1]==body and f[2]}>={15,17} and not x['objects'][str(body)]['links']];assert held
  tail=[]
  for x in samples[::-1]:
   if set(x['objects'][str(body)]['links'])!={1} or any(f[1]==body for f in x['fingers']):break
   tail.append(x)
  windows.append(dict(body=body,max_bilateral_free_rise_m=max(x['objects'][str(body)]['xyz'][2]-origin[2] for x in held),final_delta_m=[samples[-1]['objects'][str(body)]['xyz'][j]-origin[j] for j in range(3)],final_table_without_finger_tail_s=tail[0]['time']-tail[-1]['time'] if tail else 0.))
 assert windows[0]['max_bilateral_free_rise_m']>.087 and windows[0]['final_delta_m'][1]<-.055 and windows[0]['final_table_without_finger_tail_s']>1.3
 assert windows[1]['max_bilateral_free_rise_m']>.082 and windows[1]['final_delta_m'][1]>.061
 last=ctrl[-1]['receipt'];assert last['status']=='unknown' and last['steps']==4 and last['first']['sample']==[4,3] and last['stop_confirmed'] is None
 first=next(x for x in rows if x['key'][0]==last['execution'] and x['index']==[4,3]);assert any(f[:2]==[16,21] for f in first['fingers'])
 costs=[];delivery={x['wire'] for x in events if x['kind']=='delivery' and x['accepted_response']};pre={x['turn']:x['wire'] for x in events if x['kind']=='preflight'};batches=[]
 for turn in range(1,71):
  wire=(p/f'{turn}.wire').read_bytes();assert hashlib.sha256(wire).hexdigest()==pre[turn] and pre[turn] in delivery
  r=json.loads((p/f'{turn}.response').read_bytes());costs.append(r['usage']['total_tokens'])
  if turn in (42,67):
   calls=r['choices'][0]['message']['tool_calls'];nextwire=json.loads((p/f'{turn+1}.wire').read_bytes());received=[]
   for c in calls:
    v=next(json.loads(m['content']) for m in nextwire['messages'] if m.get('tool_call_id')==c['id']);assert 'unsafe concurrent actions' in json.dumps(v);received.append(dict(call=c,received=v))
   batches.append(dict(turn=turn,calls=received))
 assert sum(costs)==1194663
 scans=sum(x['scans'] for x in ctrl);steps=sum(x['receipt']['steps'] for x in ctrl);assert steps==304 and scans==7600
 unknown_messages=[json.loads(m['content']) for m in json.loads((p/'67.wire').read_bytes())['messages'] if m['role']=='tool' and last['execution'] in m['content']]
 # Unknown appears before the model's two later read attempts; retain all actual fields.
 assert unknown_messages and events[-1]['unknown'] and events[-1]['locked']
 final=json.loads((p/'70.response').read_bytes())['choices'][0]['message']['content']
 out=dict(contributor='Monitor',peer_fixed='a844e145',run=p.name,physical_windows=windows,last_receipt=last,first_retreat_contact=dict(time=first['time'],index=first['index'],fingers=first['fingers'],pairs=[x for x in first['pairs'] if set(x[2:4])=={16,21}]),rejected_read_batches=batches,unknown_original_feedback=unknown_messages,actual_all70_inputs_hash_and_delivery_matched=True,total_tokens=sum(costs),steps_including_init=steps,prescan_count=scans,final_answer=final,model_calls=0,physical_integrations=0,scope='All70 original inputs/responses plus complete provided contact/control/ledger. Two task windows and actual partial retreat distinct. Read requests existed and were rejected; offline corrected projections not counted as received/use. No new simulation, full environment reconstruction, safe-contact judgement, formal complete-task acceptance or cognitive supervision.')
 Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('S028 two lifts, retreat partial unknown, actual dual-read refusals and all70 wires independently reconciled')
if __name__=='__main__':
 import sys
 main(sys.argv[1])
