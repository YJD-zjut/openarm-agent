"""Cross-check what reached the model against the ledger, then join offline truth."""
import base64,hashlib,json,sys
from pathlib import Path
def read(f):return json.loads(f.read_text())
def rows(f):return list(map(json.loads,f.read_text().splitlines()))
def H(b):return hashlib.sha256(b).hexdigest()
root=Path(sys.argv[1])
out=root/'release'
obs={}
for log in ['eval','ct1','ct2']:
 for line in (root/(log+'.log')).read_text().splitlines():
    if not line.startswith('MROW '):continue
    z=json.loads(line[5:])
    a=z['actions'][0]
    obs[z['run']]=dict(mode=z['mode'],case=z['key'],official=z['official'],held=a['eligible_lift'],
      contact=z['track'][a['steps']-10]['gripped'],strict=z['actions'][-1].get('placed',False),reason=z['actions'][-1]['reason'])
for a in rows(out/'check.jsonl'):
 p=Path('runs')/a['run']
 r=rows(p/(p.name+'.jsonl'))
 def allof(k):return [x for x in r if x['kind']==k]
 cards=allof('card');first=cards[0]
 z,=allof('commit_check')
 s=allof('presented')
 ctx=rows(p/'context.jsonl')
 assert len(ctx)==a['requests']
 for row in ctx:
    assert row['prompt']==row['reported'] and not row['blocked']
    assert H((p/(row['wire']+'.wire')).read_bytes())==row['wire']
 for b in s:
    key=b['preview']
    assert any(c['stamp']==b['stamp'] and c['preview']==key for c in cards)
    req=read(p/(ctx[b['turn']]['wire']+'.wire'))
    parts=req['messages'][-1]['content']
    assert parts[0]['text'].endswith(read(p/f"{b['turn']}.refs.json")[key])
    for j in range(2):
        assert base64.b64decode(parts[j+1]['image_url']['url'].split(',')[1])==(p/f'{key}.{j}.card.png').read_bytes()
 assert z['shown']==any(x['stamp']==z['stamp'] and x['preview']==z['preview'] for x in s)
 same=first['preview']==z['preview']
 pre=obs[p.name] if same else obs[read(Path('runs')/('T'+a['mode'][1]+'18f')/a['key']/'run.json')['run']]
 print(json.dumps(dict(**a,result=obs[p.name],first=pre,same=same,seen=z['shown'],cards=len(s),mask=first['meta']['mask'],cam=first['cam'],pose=first['meta']['center'],overlay=z['motion_overlay'])))
