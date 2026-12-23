"""Read-only S016 original evidence reconciliation, no model or physics imports."""
import hashlib,json,os,xml.etree.ElementTree as ET
from pathlib import Path

def main(root):
    root=Path(root);p=root/'raw/run'
    def lines(f):return [json.loads(x) for x in (p/f).read_text().splitlines()]
    audit=lines('control/audit.jsonl');measure=lines('evaluation/a11.jsonl');ledger=lines('b65f727c661d4149b0d6e54fd6e06ea0.jsonl')
    world=ET.parse(p/'actual.xml').getroot().find('worldbody');bodies=[world]+list(world.iter('body'))
    geoms=[(b,g) for b in bodies for g in b.findall('geom')]
    assert [(i,bodies[i].get('name')) for i in [12,20,21]]==[(12,'gripper0_right_gripper'),(20,'basket_1_main'),(21,'bbq_sauce_1_main')]
    contacts=[]
    for r in measure:
        for q in r['pairs']:
            # Original format: geom1,geom2,body1,body2,distance,...
            assert bodies.index(geoms[q[0]][0])==q[2] and bodies.index(geoms[q[1]][0])==q[3]
            if set(q[2:4])=={12,20}:
                contacts.append(dict(index=r['index'],time=r['time'],distance_m=q[4],geometries=[geoms[i][1].get('name') for i in q[:2]]))
    assert len(contacts)==2 and contacts[0]['index']==[10,25]
    assert all(set(c['geometries'])=={'gripper0_hand_collision','basket_1_g3'} for c in contacts)
    assert audit[-1]['receipt']['first']['sample']==contacts[0]['index']
    assert audit[-1]['receipt']['stop_confirmed'] is None
    assert [a['scans'] for a in audit]==[250,875,250]
    target=[r['objects']['21'] for r in measure]
    assert not any(21 in f[:2] for r in measure for f in r['fingers'])
    maxrise=max(x['xyz'][2] for x in target)-target[0]['xyz'][2]
    assert maxrise<=0 and target[-1]['links']==[1,1,1,1]
    sums=dict(prompt_tokens=0,completion_tokens=0,total_tokens=0);calls=[]
    for n in range(1,13):
        wire=json.loads((p/f'{n}.wire').read_text());res=json.loads((p/f'{n}.response').read_text())
        for k in sums:sums[k]+=res['usage'][k]
        assert res['choices'][0]['finish_reason']!='length'
        calls.extend((n,c['id'],c['function']['name']) for c in res['choices'][0]['message'].get('tool_calls',[]))
    assert sums['total_tokens']==169135
    move=next(r for r in ledger if r['kind']=='receipt' and r.get('result',{}).get('reason')=='contact_latch')
    callid=move['call_id'];assert next(n for n,c,k in calls if c==callid)==10
    wire11=json.loads((p/'11.wire').read_text());tool=[json.loads(m['content']) for m in wire11['messages'] if m.get('role')=='tool' and m.get('tool_call_id')==callid]
    assert len(tool)==1
    delivered=tool[0]['receipt']
    assert delivered['execution']==move['result']['execution']
    assert {k:delivered[k] for k in move['result']}==move['result']
    assert set(delivered)-set(move['result'])=={'original_move','resolved_frame'}
    actual_request=json.loads(json.loads((p/'10.response').read_text())['choices'][0]['message']['tool_calls'][0]['function']['arguments'])
    assert delivered['original_move']==actual_request
    assert delivered['resolved_frame']=='world point m, orientation xyzw'
    assert delivered['body']['contact_validity']['current']=='unknown'
    end=next(r for r in reversed(ledger) if r['kind']=='end')
    out=dict(contributor='Monitor',archive_sha256=hashlib.sha256((root/'evidence.tar.xz').read_bytes()).hexdigest(),contacts=contacts,scan_counts=[a['scans'] for a in audit],measurements=len(measure),target_max_rise_m=maxrise,target_final_delta_m=target[-1]['xyz'][2]-target[0]['xyz'][2],usage=sums,tools=calls,interruption_delivered_in_request=11,actual_steps=move['result']['actual_steps'],last_execution=move['result']['execution'],stop_confirmed=None,end=end,model_calls=0,physical_integrations=0,scope='All original pair geom/body cross-links checked against saved expanded XML ordering, not recompiled model or independent physical reproduction. Interruption delivery confirmed; evaluator identity remains offline.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

if __name__=='__main__':
    import sys
    main(sys.argv[1])
