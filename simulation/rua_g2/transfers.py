"""Verify receipt-to-image recovery and exact model source on new G2 archives."""
import base64,hashlib,json,sys
from pathlib import Path
from collections import Counter
from cross import raw

def recall():
    p=Path('r03c_data/G2R01')
    audit=json.loads((p/'audit.json').read_bytes())
    for key in ('wire','response'):
        b=(p/('recall.'+key)).read_bytes()
        assert hashlib.sha256(b).hexdigest()==audit[key]
    response=json.loads((p/'recall.response').read_bytes())
    assert response['usage']['total_tokens']==audit['tokens']
    hist=json.loads((p/'recall.wire').read_bytes())['messages']
    original=json.loads(raw('GS01','42.wire'))['messages'][4:]
    for i in [117,118]:
        old=original[i-116]
        labels=[(j,c) for j,m in enumerate(hist) if isinstance(c:=m['content'],list)
                and c[0].get('text')=='Historical tile for record '+str(i)]
        (j,c),=labels
        assert c[1:]==original[i+2-116]['content']
        ref,=[r for r in audit['records'] if r['index']==i]
        assert old['tool_call_id']==ref['receipt']
        assert hashlib.sha256(base64.b64decode(c[-1]['image_url']['url'].split(',')[1])).hexdigest()==ref['png']
        print('G2R01',i,'message',j,ref['receipt'],ref['png'])
    print('received response',response['usage']['total_tokens'],'not proof of recognition')


def joined(tag):
    p=Path('r03c_data')/tag
    events=list(map(json.loads,raw(tag,next(p.glob('?'*32+'.jsonl')).name).splitlines()))
    group=lambda k:[x for x in events if x['kind']==k]
    intents=group('g2_intent')
    roots=[x for x in intents if x['parent'] is None]
    n=0
    selected=0
    for i,(a,b) in enumerate(zip(group('capacity_choice'),group('preflight'),strict=True),1):
        w=json.loads(raw(tag,str(i)+'.wire'))
        assert a['spent_prior']==b['spent'] and a['selected']+w['max_tokens']<=a['window']
        selected+=int(a['compressed'])
        if not (p/f'{i}.response').exists():
            assert events[-1]==b
            print(tag,'no response',i)
            break
        r=json.loads(raw(tag,str(i)+'.response'))
        for c in r['choices'][0]['message'].get('tool_calls') or []:
            x,=[z for z in roots if z['cid']==c['id']]
            f=c['function']
            y,=[z for z in group('g2_result') if z['cid']==x['cid']]
            if x['tool']=='invalid_batch':
                assert len(r['choices'][0]['message']['tool_calls'])>1
                assert y['status']=='not_started' and not y.get('execution')
                assert x['args']=={'error':'unsafe concurrent actions'}
                print('raw / normalized',i,f,x['tool'],y['status'])
            else:
                assert (x['tool'],x['args'])==(f['name'],json.loads(f['arguments']))
            if x['tool']=='recall':
                print(i,x['args'],y['status'])
            n+=1
    assert len(roots)==n
    print(tag,'model calls',n,'delegated',len(intents)-n,'compressed',selected,Counter(x['tool'] for x in roots))


if __name__=='__main__':
    recall()
    for tag in sys.argv[1:]:
        joined(tag)
