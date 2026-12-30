"""Offline-only audit of the actual opening payload and descent boundaries."""
import hashlib
import json
import re
from pathlib import Path

def read(tag):
    directory = Path(__file__).parent/'results'/tag
    hashes = {k:v for v,k in (r.split('  ',1) for r in (directory/'originals.sha256').read_text().splitlines())}
    run = json.loads((directory/'goals.json').read_text())['run']
    def get(path):
        key=run+'/'+path
        b=(Path('runs')/key).read_bytes()
        if hashlib.sha256(b).hexdigest()!=hashes[key]:
            raise ValueError(key)
        return b
    ev=list(map(json.loads,get(next(Path('runs',run).glob('?'*32+'.jsonl')).name).splitlines()))
    deliveries={e['wire'] for e in ev if e['kind']=='delivery' and e['accepted_response']}
    turns=[]; absent=[]; goals={}; compressed=[]
    for e in ev:
        if e['kind'] in ('current_user_task','research_followup'):
            goal=e
            goals[goal['id']]=[]
        if e['kind']=='capacity_choice' and e['compressed']:compressed.append([e['full'],e['selected']])
        if e['kind']!='preflight':continue
        wire=get(str(e['turn'])+'.wire')
        if hashlib.sha256(wire).hexdigest() not in deliveries:raise ValueError(e['turn'])
        b=json.loads(wire)
        prefix='Active goal (same ID denotes continuation): '
        headers=[json.JSONDecoder().raw_decode(m['content'][len(prefix):])[0] for m in b['messages']
                 if m['role']=='user' and isinstance(m['content'],str) and m['content'].startswith(prefix)]
        if len(headers)!=1 or headers[0]['event_id']!=goal['id'] or headers[0]['task']!=goal['task']:
            raise ValueError(('goal header',e['turn']))
        goals[goal['id']].append(e['turn'])
        fs=[u['function'] for u in b['tools'] if u['function']['name']=='lower_until_support']
        if not fs:absent.append(e['turn'])
        elif 'One paced segment per call' in fs[0]['description']:turns.append(e['turn'])
        if e['turn']==1:first=b
    audit={x['receipt']['execution']:x['receipt'] for x in map(json.loads,get('control/audit.jsonl').splitlines())}
    rows=list(map(json.loads,get('evaluation/a11.jsonl').splitlines()))
    segments=[]
    for e in ev:
        if e['kind']!='dispatch' or not e['cmd'].get('until_support'):continue
        key=e['execution']
        i=next(i for i,x in enumerate(rows) if x['key'][0]==key)
        end=next(x for x in rows[i:] if x['terminal'] and x['key'][0]==key)
        segments.append(dict(receipt=audit[key],tcp_start=rows[i-1]['tcp'],target=e['cmd']['xyz'],
            tcp_end=end['tcp'],clearance_m={k:v['clearance'] for k,v in end['objects'].items()}))
    return first,dict(delivered=len(deliveries),active=goals,compressed=compressed,absent=absent,disclosed=turns,segments=segments)

def compare():
    (a,u),(b,v)=[read(t) for t in ('R08S014','R08S015')]
    def norm(m):
        return re.sub('[0-9a-f]{32}', '<id>',json.dumps(m))
    changed=[x['function']['name'] for x,y in zip(a['tools'],b['tools'],strict=True) if x!=y]
    return dict(normalized_messages_match=norm(a['messages'])==norm(b['messages']),
                initial_visual_payload_match=a['messages'][2]['content'][1:]==b['messages'][2]['content'][1:],
                model_config_match=all(a[k]==b[k] for k in ('model','temperature','reasoning_effort')),
                first_output_caps=[a['max_tokens'],b['max_tokens']],changed_tools=changed,S014=u,S015=v)

if __name__=='__main__':print(json.dumps(compare(),indent=2))
