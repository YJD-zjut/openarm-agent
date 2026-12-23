"""Read-only original compare_rolls availability versus selection and physical effect."""
import hashlib,json,os,xml.etree.ElementTree as ET
from pathlib import Path

def main(root):
    root=Path(root);p=root/'raw/583d6e5702214b13b755d0c86b378cfc';ledger=[json.loads(x) for x in next(p.glob('[0-9a-f]'*32+'.jsonl')).read_text().splitlines()]
    avail=[];calls=[];total=0
    for i in range(1,6):
        w=json.loads((p/f'{i}.wire').read_text());r=json.loads((p/f'{i}.response').read_text());names={t['function']['name'] for t in w['tools']};avail.append(dict(turn=i,offered='compare_rolls' in names));total+=r['usage']['total_tokens']
        assert ('compare_rolls' in names)==(i<5)
        for c in r['choices'][0]['message'].get('tool_calls',[]):calls.append(c['function']['name'])
    assert total==59014 and 'compare_rolls' not in calls
    c=json.loads((p/'4.response').read_text())['choices'][0]['message']['tool_calls'][0];assert c['function']['name']=='execute_plan' and json.loads(c['function']['arguments'])=={'ref':'p1'}
    result=next(x['result'] for x in ledger if x['kind']=='receipt' and x.get('call_id')==c['id']);assert result['status']=='interrupted' and result['actual_steps']==33
    received=next(json.loads(m['content']) for m in json.loads((p/'5.wire').read_text())['messages'] if m.get('tool_call_id')==c['id']);received=received.get('receipt',received);assert all(received[k]==v for k,v in result.items())
    a11=[json.loads(x) for x in (p/'evaluation/a11.jsonl').read_text().splitlines()];world=ET.parse(p/'actual.xml').getroot().find('worldbody');bs=[world]+list(world.iter('body'));gs=[(b,g) for b in bs for g in b.findall('geom')]
    contacts=[]
    for r in a11:
        for q in r['pairs']:
            assert [bs.index(gs[g][0]) for g in q[:2]]==q[2:4]
            if set(q[:2])=={89,66}:contacts.append(dict(index=r['index'],distance_m=q[4],names=[gs[g][1].get('name') for g in q[:2]]))
    assert contacts[0]['index']==[33,20]
    assert not any(21 in f[:2] for r in a11 for f in r['fingers']);z=[r['objects']['21']['xyz'][2] for r in a11];assert max(z)<=z[0]
    out=dict(contributor='Monitor',archive_sha256=hashlib.sha256((root/'evidence.tar.xz').read_bytes()).hexdigest(),offered=avail,actual_tools=calls,root_tokens=total,actual_steps=33,interruption_delivered_turn=5,first_contacts=contacts[:2],model_calls=0,physical_integrations=0,scope='Actual opportunity/nonselection and original physical failure, not internal model consideration, compare_rolls utility, hypothetical recovery or reason for nonselection. No forced tool use and no new trial.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

if __name__=='__main__':
    import sys
    main(sys.argv[1])
