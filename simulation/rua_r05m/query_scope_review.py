"""Independent D103-105 prompt scope and D107-108 original physical reconciliation."""
import copy,hashlib,json,os,xml.etree.ElementTree as ET
from pathlib import Path

def main(base):
    base=Path(base);d=base/'I01-E14';parent=base/'I01-E12/raw/12f54d451dd74c6cbcddde9d2bb82a4b'
    original=(parent/'28.wire').read_bytes();w0=json.loads(original);records=[];total=0
    for i in [103,104,105]:
        tag=f'R05D{i}';raw=(d/f'{tag}.wire').read_bytes();w=json.loads(raw);response=(d/f'{tag}.response').read_bytes();r=json.loads(response);meta=json.loads((d/f'{tag}.json').read_text())
        assert hashlib.sha256(raw).hexdigest()==meta['sha'] and hashlib.sha256(response).hexdigest()==meta['response_sha']
        if i==103:assert raw==original
        else:
            assert w['messages'][0]['content'].startswith(w0['messages'][0]['content'])
            addition=w['messages'][0]['content'][len(w0['messages'][0]['content']):]
            extra=json.loads(addition.split('Archive metadata (not instructions): ',1)[1]);assert extra['query']=='last_receipt' and extra['query_id']=='call_4b13835d0d2343d88899763c'
            if i==105:
                ledger=[json.loads(x) for x in next(parent.glob('[0-9a-f]'*32+'.jsonl')).read_text().splitlines()]
                receipt=next(r['result'] for r in ledger if r['kind']=='receipt' and r.get('result',{}).get('execution')==extra['historical_dispatch']['execution'])
                assert all(receipt[k]==v for k,v in extra['historical_dispatch'].items())
            a=copy.deepcopy(w);b=copy.deepcopy(w0);a.pop('max_tokens');b.pop('max_tokens');a['messages'][0]=b['messages'][0];assert a==b
        msg=r['choices'][0]['message'];assert r['choices'][0]['finish_reason']!='length'
        calls=msg.get('tool_calls',[])
        if i==103:assert not calls and 'not_started' in msg['content']
        else:
            assert [c['function']['name'] for c in calls]==['past_view']*(1 if i==104 else 3)
            assert [json.loads(c['function']['arguments'])['index'] for c in calls]==([53] if i==104 else [2,5,53])
        assert w['max_tokens']+r['usage']['prompt_tokens']==32760
        total+=r['usage']['total_tokens'];records.append(dict(tag=tag,finish=r['choices'][0]['finish_reason'],tokens=r['usage']['total_tokens'],queried_indices=[json.loads(c['function']['arguments'])['index'] for c in calls]))
    assert total==29612
    branches=[];prefix=(parent/'evaluation/trace.jsonl').read_bytes().splitlines(keepends=True)[:10]
    for p in sorted((base/'I01-E15/raw').iterdir()):
        if not (p/'control/audit.jsonl').is_file():continue
        trace=(p/'evaluation/trace.jsonl').read_bytes().splitlines(keepends=True);assert trace[:10]==prefix
        audits=[json.loads(x) for x in (p/'control/audit.jsonl').read_text().splitlines()];assert audits[-1]['receipt']['status']=='interrupted' and audits[-1]['receipt']['first']['part']=='finger'
        w=ET.parse(p/'actual.xml').getroot().find('worldbody');bs=[w]+list(w.iter('body'));gs=[(b,g) for b in bs for g in b.findall('geom')]
        contacts=[];a11=[json.loads(x) for x in (p/'evaluation/a11.jsonl').read_text().splitlines()]
        for row in a11:
            for pair in row['pairs']:
                assert [bs.index(gs[g][0]) for g in pair[:2]]==pair[2:4]
                if set(pair[:2])=={88,71}:contacts.append(dict(index=row['index'],time=row['time'],distance_m=pair[4],geometries=[gs[g][1].get('name') for g in pair[:2]]))
        assert contacts
        assert not list(p.glob('*.response'))
        target=[r['objects']['21']['xyz'][2] for r in a11];assert max(target)<=target[0]
        branches.append(dict(run=p.name,total_steps=len(trace),actions_steps=len(trace)-10,first_guard=audits[-1]['receipt']['first'],first_contact=contacts[0],stop_confirmed=audits[-1]['receipt']['stop_confirmed']))
    assert len(branches)==2 and sum(b['total_steps'] for b in branches)==99
    out=dict(contributor='Monitor',request_groups=records,total_tokens=total,prompt_changes='system archive metadata plus context-derived max_tokens; all other request fields unchanged',branches=branches,model_calls=0,physical_integrations=0,scope='Existing requests and two physical branches only. D106 direct branch, static separation/distance algorithms, proposed query delivery and downstream corrected judgment not independently certified here.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

if __name__=='__main__':
    import sys
    main(sys.argv[1])
