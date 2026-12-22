"""S013 historical parser comparison without reissuing any camera request."""
from hashlib import sha256
import json,sys
from pathlib import Path
from rua_r05.signal_history import check,one
from rua_r05.workspace import Session
from rua_r05.asset_access import read
from rua_r05.assets import Assets
from r04b_previews import PreviewSet
from tempfile import TemporaryDirectory

root=Path(sys.argv[1])
metadata={}
with one(root.glob('?'*32+'.jsonl')).open() as f:
    for line in f:
        e=json.loads(line)
        if e['kind']=='preflight':
            metadata[e['turn']]=e['wire']
            if e['turn']==107:break
hashes={}
def load(n,kind):
    name=f'{n}.{kind}'
    raw=(root/name).read_bytes()
    hashes[name]=sha256(raw).hexdigest()
    if kind=='wire':check(hashes[name]==metadata[n],'wire')
    return json.loads(raw)
def choice(n):return one(load(n,'response')['choices'])
def receipt(n,cid):
    return json.loads(one(m['content'] for m in load(n+1,'wire')['messages'] if m.get('tool_call_id')==cid))

saved={}
for n in (95,96):
    c=one(choice(n)['message']['tool_calls'])
    check(c['function']['name']=='workspace','program')
    saved[json.loads(c['function']['arguments'])['key']]=receipt(n,c['id'])['output']['result']
msg=load(105,'wire')['messages'][0]['content']
check('Historical saved keys: '+json.dumps(list(saved)) in msg,'advertised keys')
c=choice(105)
s=object.__new__(Session)
snapshot=json.loads(one(m["content"][0]["text"] for m in load(105,"wire")["messages"] if isinstance(m["content"],list)))["snapshot"]
prior=PreviewSet.parse_calls(s,c,snapshot,spatial=True)
after=s.parse_calls(c,snapshot,spatial=True)
check([n for _,n,a in after]==['read_asset','read_asset','observe'],'sequence')
check([i for i,n,a in after]==[v['id'] for v in c['message']['tool_calls']],'identity')
with TemporaryDirectory() as folder:
    store=Assets(Path(folder)/'empty.jsonl')
    for cid,n,a in after:
        old=receipt(105,cid)
        check(old['status']=='not_started' and old['output']['error']=='unsafe concurrent actions','original rejection')
        if n=='read_asset':
            w=read(store,saved,a['key'])['workspace']
            check(w['value']==saved[a['key']] and w['verification']=='unverified','value')
next_call=one(choice(106)['message']['tool_calls'])
check(next_call['function']['name']=='observe' and receipt(106,next_call['id'])['status']=='read','separate capture')
print(json.dumps(dict(hashes=hashes,prior=prior,candidate=after,verified_key_lookup=list(saved),
        actual_followup='observe alone returned read',scope='Offline parser + historical value lookup only. No new image, decision or physical effect.'),indent=2))
