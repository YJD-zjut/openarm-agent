"""External consistency of the deposited Q13 timing extract and original requests."""
import json,re,sys,os
from pathlib import Path
from rua_r04a.panda_files import archive
p,checks=map(Path,sys.argv[1:])
read=lambda f:json.loads(f.read_bytes())
log=read(checks/'service.json')['tail']
assert len(log)==109
cursor=0
for tag in ('R04S151','R04S152'):
    root=p/'r03c_data'/tag
    fs,n,wire,data=archive(root)
    e=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    decisions=[x for x in e if x['kind']=='capacity_choice']
    report=read(checks/(tag+'.json'))
    assert len(report['turns'])==len(decisions)==n
    actions={r['receipt']['execution']:r['end'] for r in data('boundary.jsonl')[1:]}
    wraps=[]
    for i,(turn,cap) in enumerate(zip(report['turns'],decisions),1):
        w=wire(i);reply=read(root/f'{i}.response')
        u=reply['usage'];row=log[cursor];cursor+=1
        m=re.search(r'pp=(\d+)/(\d+)c .*tg=(\d+) .*end=(\w+)',row[-1])
        assert int(m[1])==turn['sent']==u['prompt_tokens']==cap['selected']
        assert int(m[2])==u['prompt_tokens_details']['cached_tokens']
        assert int(m[3])==u['completion_tokens']==turn['completion']
        assert m[4]=='stop'
        choice=reply['choices'][0]
        assert choice['finish_reason']==('tool_calls' if choice['message'].get('tool_calls') else 'stop')
        assert cap['compressed']==turn['projected']
        assert turn['recall'] and 'recall' in {t['function']['name'] for t in w['tools']}
        wrap=any('budget reached' in l for l in row)
        assert wrap==turn['server_wrap']
        if wrap:wraps.append(i)
    refs=json.JSONDecoder().raw_decode(w['messages'][2]['content'].partition('record. ')[2])[0]
    seen={r['execution']:r['historical_boundary_only']['step'] for r in refs if 'historical_boundary_only' in r}
    assert actions==seen
    print(tag,'history',len(seen),'projected',sum(x['compressed'] for x in decisions),'wrap',len(wraps),wraps,'last',turn['finish'])
