"""Independent identity-partitioned S022 physical, authority and actual-wire audit."""
import hashlib,json,math,os,xml.etree.ElementTree as ET
from pathlib import Path

def main(root):
    root=Path(root);p=root/'raw/ad765c62a0fd4546a9d7c5dd907bcc94'
    ledger=[json.loads(x) for x in next(p.glob('[0-9a-f]'*32+'.jsonl')).read_text().splitlines()]
    rows=[json.loads(x) for x in (p/'evaluation/a11.jsonl').read_text().splitlines()]
    ds=[(i,x) for i,x in enumerate(ledger) if x['kind']=='dispatch'];follow=next(i for i,x in enumerate(ledger) if x['kind']=='research_followup')
    firstkeys={x['execution'] for i,x in ds if i<follow};bluekeys=[x['execution'] for i,x in ds if i>follow][:9]
    assert len(firstkeys)==8 and len(bluekeys)==9
    settled=next(x for x in rows if x['key'][0]=='init' and x['terminal'])
    def stats(body,keys):
        rr=[x for x in rows if x['key'][0] in keys];initial=settled['objects'][str(body)]['xyz']
        held=[x for x in rr if {f[0] for f in x['fingers'] if f[1]==body and f[2]} >= {15,17} and not x['objects'][str(body)]['links']]
        assert held
        high=next(x for x in held if x['objects'][str(body)]['xyz'][2]-initial[2]>.03)
        end=rr[-1]['objects'][str(body)]['xyz'];tail=[]
        for x in reversed(rr):
            if set(x['objects'][str(body)]['links'])!={1} or any(f[1]==body for f in x['fingers']):break
            tail.append(x)
        assert tail
        withdrawal_key=rr[-1]['key'][0];prev=next(x for x in reversed(rr) if x['key'][0]!=withdrawal_key)
        return dict(body=body,executions=list(keys),max_free_bilateral_rise_m=max(x['objects'][str(body)]['xyz'][2]-initial[2] for x in held),max_free_bilateral_clearance_m=max(x['objects'][str(body)]['clearance'] for x in held),final_y_from_settled_initial_m=end[1]-initial[1],final_y_from_first_high_m=end[1]-high['objects'][str(body)]['xyz'][1],table_without_finger_tail_s=tail[0]['time']-tail[-1]['time'],tail_position_drift_m=math.dist(tail[0]['objects'][str(body)]['xyz'],tail[-1]['objects'][str(body)]['xyz']),withdrawal_tcp_distance_m=math.dist(rr[-1]['tcp'],prev['tcp']),last_time_s=rr[-1]['time'])
    yellow=stats(19,sorted(firstkeys,key=lambda x:int(x.split('/')[-1])));blue=stats(21,bluekeys)
    assert yellow['final_y_from_settled_initial_m']>-.05 and yellow['final_y_from_first_high_m']<-.05
    assert blue['final_y_from_settled_initial_m']>.05 and blue['max_free_bilateral_rise_m']>.06 and blue['withdrawal_tcp_distance_m']>.1
    assert yellow['table_without_finger_tail_s']>1 and blue['table_without_finger_tail_s']>1
    world=ET.parse(p/'actual.xml').getroot().find('worldbody');bs=[world]+list(world.iter('body'));gs=[(b,g) for b in bs for g in b.findall('geom')]
    control=[json.loads(x) for x in (p/'control/audit.jsonl').read_text().splitlines()];last=control[-1]['receipt'];exe=last['execution']
    final=[x for x in rows if x['key'][0]==exe];contact=[]
    for x in final:
        for q in x['pairs']:
            assert [bs.index(gs[g][0]) for g in q[:2]]==q[2:4]
            if set(q[2:4])=={21,24}:contact.append(dict(index=x['index'],geoms=q[:2],bodies=q[2:4],distance_m=q[4],position_m=q[5]))
    assert contact[0]['index']==last['first']['sample']==[5,19]
    assert {tuple(x['index']) for x in contact}=={(5,i) for i in range(19,25)}
    dispatch_index=next(i for i,x in ds if x['execution']==exe);assert not any(x['kind']=='dispatch' for x in ledger[dispatch_index+1:])
    c=json.loads((p/'91.response').read_text())['choices'][0]['message']['tool_calls'][0]
    rec=next(x['result'] for x in ledger if x['kind']=='receipt' and x.get('call_id')==c['id'])
    w92=json.loads((p/'92.wire').read_text());delivered=next(json.loads(x['content']) for x in w92['messages'] if x.get('tool_call_id')==c['id'])
    assert delivered['receipt']==rec and rec['status']=='unknown' and delivered['physical_stop']=='not established'
    assert last['stop_confirmed'] is None and final[-1]['index']==[5,26]
    assert sorted(x['function']['name'] for x in w92['tools'])==['last_receipt','past_view']
    responses=[json.loads((p/f'{i}.response').read_text()) for i in range(1,101)]
    assert sum(x['usage']['total_tokens'] for x in responses)==1716614
    calls=[x['function']['name'] for r in responses[91:] for x in r['choices'][0]['message'].get('tool_calls',[])]
    assert set(calls)<={'last_receipt','past_view'}
    histories=[]
    for n in (64,65):
        wire=json.loads((p/f'{n}.wire').read_text());text=next(m['content'] for m in wire['messages'] if isinstance(m.get('content'),str) and m['content'].startswith('Historical references'))
        hist,_=json.JSONDecoder().raw_decode(text[text.index('[{'):]);found=[h for h in hist if h.get('execution') in bluekeys]
        assert len(found)==9 and {h['execution'] for h in found}==set(bluekeys)
        histories.append(dict(turn=n,delivered_executions=found,sha256=hashlib.sha256((p/f'{n}.wire').read_bytes()).hexdigest()))
    post61=sum(x['usage']['total_tokens'] for x in responses[61:]);post91=sum(x['usage']['total_tokens'] for x in responses[91:])
    assert post61==535113 and post91==55002
    scans=sum(x['scans'] for x in control);steps=sum(x['receipt']['steps'] for x in control if x['receipt']['execution']!='init');assert steps+10==284 and scans==(steps+10)*25
    assert ledger[-1]['locked'] and ledger[-1]['unknown']
    out=dict(contributor='Monitor',peer_fixed='7ca4a655',archive_sha256=hashlib.sha256((root/'evidence.tar.xz').read_bytes()).hexdigest(),yellow_first_answer=yellow,blue_before_reapproach=blue,first_recontact=contact[0],recontact_samples=[list(x) for x in sorted({tuple(q['index']) for q in contact})],last_control_receipt=last,unknown_receipt_delivered_exactly=True,last_fingers=final[-1]['fingers'],terminal=ledger[-1],post_unknown_actual_tools=calls,visible_history_before_reapproach=histories,requests=100,total_tokens=1716614,tokens_after_turn61=post61,tokens_after_turn91=post91,physical_control_steps_including_init=284,controlled_steps=steps,prescan_records=scans,body_geometries={str(i):dict(name=bs[i].get('name'),geoms=[dict(name=g.get('name'),rgba=g.get('rgba'),material=g.get('material')) for b,g in gs if b is bs[i]]) for i in (19,21,24)},final_answer=responses[-1]['choices'][0]['message']['content'],model_calls=0,physical_integrations=0,scope='Independent original telemetry and selected wire field audit, not all-round visual recognition, physical stop certification, shared integration acceptance or permission to relabel the terminal score. Earlier physical effects and subsequent unknown remain separate; static model names do not determine semantic identity.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('S022 original physical windows, selected model delivery, recontact and resource accounting verified')

if __name__=='__main__':
    import sys
    main(sys.argv[1])
