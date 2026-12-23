"""Independent original S017/D093/94 reconciliation; no simulation/model execution."""
import hashlib,json,math,os,xml.etree.ElementTree as ET
from pathlib import Path

def main(base):
    base=Path(base);p=base/'I01-E09/raw/2beec41603a04cbc97996245b6b62b10'
    def rows(root,name):return [json.loads(x) for x in (root/name).read_text().splitlines()]
    ledger=rows(p,'aa1b00f685b34c04b1b6d72073419a31.jsonl');measure=rows(p,'evaluation/a11.jsonl')
    w=ET.parse(p/'actual.xml').getroot().find('worldbody');bodies=[w]+list(w.iter('body'));geoms=[(b,g) for b in bodies for g in b.findall('geom')]
    assert bodies[21].get('name')=='bbq_sauce_1_main'
    contacts=[]
    for r in measure:
        for pair in r['pairs']:
            assert [bodies.index(geoms[g][0]) for g in pair[:2]]==pair[2:4]
            if set(pair[2:4])=={12,20}:contacts.append(dict(index=r['index'],time=r['time'],distance_m=pair[4],names=[geoms[g][1].get('name') for g in pair[:2]]))
    assert contacts and all(set(c['names'])=={'basket_1_g3','gripper0_hand_collision'} for c in contacts)
    target=[r['objects']['21']['xyz'][2] for r in measure]
    assert max(target)==target[0] and not any(21 in f[:2] for r in measure for f in r['fingers'])
    wire=json.loads((p/'10.wire').read_text());preview=next(json.loads(m['content']) for m in wire['messages'] if m.get('role')=='tool' and json.loads(m['content']).get('ref')=='p4')
    assert preview['prediction']['peak']['palm']==629 and preview['prediction']['peak']['finger']==0
    assert preview['prediction']['aperture']['visible_samples']==0
    response=json.loads((p/'10.response').read_text());call=response['choices'][0]['message']['tool_calls'][0]
    assert call['function']['name']=='execute_plan' and json.loads(call['function']['arguments'])=={'ref':'p4'}
    original=next(r['result'] for r in ledger if r['kind']=='receipt' and r.get('call_id')==call['id'])
    wire11=json.loads((p/'11.wire').read_text());delivered=next(json.loads(m['content']) for m in wire11['messages'] if m.get('tool_call_id')==call['id']);delivered=delivered.get('receipt',delivered)
    assert {k:delivered[k] for k in original}==original
    assert original['body']['contact_validity']['current']=='unknown'
    tokens=sum(json.loads((p/f'{i}.response').read_text())['usage']['total_tokens'] for i in range(1,13));assert tokens==162446
    prefix=(p/'evaluation/trace.jsonl').read_bytes().splitlines(keepends=True)[:47];branches=[]
    for tag in ['7df9dd9bf72d49e8951ce2721e26d590','b0ee16c02d0f4a1486273a9770c09781']:
        q=base/'I01-E10/raw'/tag
        trace=(q/'evaluation/trace.jsonl').read_bytes().splitlines(keepends=True)
        assert trace[:47]==prefix
        records=rows(q,'evaluation/a11.jsonl');assert not any(r['fingers'] for r in records)
        lg=rows(q,next(q.glob('[0-9a-f]'*32+'.jsonl')).name);end=next(r for r in reversed(lg) if r['kind']=='end')
        assert not end['locked'] and not end['unknown']
        receipt=next(r['result'] for r in reversed(lg) if r['kind']=='receipt' and r.get('result',{}).get('status')=='motion_completed')
        assert receipt['status']=='motion_completed'
        err=math.dist(receipt['body']['eef'],[.075,.116,.075]);assert err<.002
        assert not list(q.glob('*.response'))
        branches.append(dict(run=tag,total_steps=len(trace),post_prefix_steps=len(trace)-47,position_error_m=err,rotation_rad=receipt.get('rotation_error_rad'),end=end))
    out=dict(contributor='Monitor',source='65693de',archives={t:hashlib.sha256((base/t/n).read_bytes()).hexdigest() for t,n in [('I01-E09','evidence.tar.xz'),('I01-E10','branches.tar.xz')]},original_tokens=tokens,contacts=contacts,p4_delivered_before_execution=True,p4_visible_palm_peak=629,p4_aperture_visible_samples=0,actual_interrupted_steps=original['actual_steps'],branches=branches,model_calls=0,physical_integrations=0,scope='Original raw temporal/contact/receipt and byte-identical prefix audit. No independent physics reproduction or claim of autonomous alternate posture selection or successful grasp.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

if __name__=='__main__':
    import sys
    main(sys.argv[1])
