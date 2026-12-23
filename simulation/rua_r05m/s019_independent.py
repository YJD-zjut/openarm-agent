"""Independent raw S019 and two matched yaw branches; no simulator/model calls."""
import hashlib,json,math,os,xml.etree.ElementTree as ET
from pathlib import Path

def main(base):
    base=Path(base);p=base/'I01-E18/raw/025d082562324bfda1dd3e1978a0b1a1'
    def rows(p,f):return [json.loads(x) for x in (p/f).read_text().splitlines()]
    ledger=rows(p,next(p.glob('[0-9a-f]'*32+'.jsonl')).name);measure=rows(p,'evaluation/a11.jsonl')
    world=ET.parse(p/'actual.xml').getroot().find('worldbody');bs=[world]+list(world.iter('body'));gs=[(b,g) for b in bs for g in b.findall('geom')]
    contacts=[]
    for r in measure:
        for v in r['pairs']:
            assert [bs.index(gs[g][0]) for g in v[:2]]==v[2:4]
            if set(v[:2])=={89,66}:contacts.append(dict(index=r['index'],distance_m=v[4],geometries=[gs[g][1].get('name') for g in v[:2]]))
    assert contacts[0]['index']==[5,13]
    prediction=next(json.loads(m['content']) for m in json.loads((p/'25.wire').read_text())['messages'] if m.get('role')=='tool' and json.loads(m['content']).get('ref')=='p15')
    assert prediction['prediction']['peak']['palm']==1660
    call=json.loads((p/'25.response').read_text())['choices'][0]['message']['tool_calls'][0];assert call['function']['name']=='execute_plan' and json.loads(call['function']['arguments'])=={'ref':'p15'}
    rec=next(x['result'] for x in ledger if x['kind']=='receipt' and x.get('call_id')==call['id'])
    delivered=next(json.loads(m['content']) for m in json.loads((p/'26.wire').read_text())['messages'] if m.get('tool_call_id')==call['id']);delivered=delivered.get('receipt',delivered)
    assert {k:delivered[k] for k in rec}==rec and rec['actual_steps']==5
    total=0;previews=[];preview_turns=[];execute_turns=[]
    for i in range(1,27):
        r=json.loads((p/f'{i}.response').read_text());total+=r['usage']['total_tokens'];assert r['choices'][0]['finish_reason']!='length'
        for c in r['choices'][0]['message'].get('tool_calls',[]):
            if c['function']['name']=='preview_move':
                previews.append(json.loads(c['function']['arguments']));preview_turns.append(i)
            if c['function']['name']=='execute_plan':execute_turns.append(i)
    assert total==463063 and len(previews)==16 and all(a['yaw_world_rad']==0 for a in previews)
    post_hover_count=sum(i>execute_turns[0] for i in preview_turns);assert post_hover_count==15
    target=[r['objects']['21']['xyz'][2] for r in measure];assert max(target)<=target[0]
    assert not any(21 in x[:2] for r in measure for x in r['fingers'])
    prefix=(p/'evaluation/trace.jsonl').read_bytes().splitlines(keepends=True)[:47];branches=[]
    for q in sorted((base/'I01-E19/raw').iterdir()):
        if not (q/'control/audit.jsonl').is_file():continue
        trace=(q/'evaluation/trace.jsonl').read_bytes().splitlines(keepends=True);assert trace[:47]==prefix
        a11=rows(q,'evaluation/a11.jsonl');assert not any(r['fingers'] for r in a11)
        lg=rows(q,next(q.glob('[0-9a-f]'*32+'.jsonl')).name);end=next(r for r in reversed(lg) if r['kind']=='end');assert not end['locked'] and not end['unknown']
        last=next(r['result'] for r in reversed(lg) if r['kind']=='receipt' and r.get('result',{}).get('status')=='motion_completed')
        err=math.dist(last['body']['eef'],prediction['args']['xyz_m']);assert err<.003
        assert not list(q.glob('*.response'))
        branches.append(dict(run=q.name,total_steps=len(trace),post_prefix_steps=len(trace)-47,target_error_m=err,end=end))
    assert len(branches)==2 and sum(r['total_steps'] for r in branches)==149
    out=dict(contributor='Monitor',archives={d:hashlib.sha256((base/d/'evidence.tar.xz').read_bytes()).hexdigest() for d in ['I01-E18','I01-E19']},root_tokens=total,preview_total=16,post_hover_previews=post_hover_count,all_yaw_zero=True,p15_peak_palm_delivered=1660,first_actual_contacts=contacts[:2],actual_interrupted_steps=5,complete_feedback_delivered_turn=26,branches=branches,model_calls=0,physical_integrations=0,scope='Raw physical/contact and actual input/receipt timing audit. D111/112 static interpolation, closure, history attribution and fully autonomous yaw correction not certified here.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

if __name__=='__main__':
    import sys
    main(sys.argv[1])
