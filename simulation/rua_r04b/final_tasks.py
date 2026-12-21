"""Read-only cross-check of series incl. non-answer service files."""
from pathlib import Path
import json,hashlib,os,sys
from rua_r04a.panda_files import archive
out=Path(os.environ['R04_OUTPUT'])
for tag in sys.argv[2:]:
    p=Path(sys.argv[1])/'r03c_data'/('R04S'+tag)
    files,n,wire,data=archive(p)
    f=next(p.glob('?'*32+'.jsonl'))
    assert hashlib.sha256(f.read_bytes()).hexdigest()==files[f.name]
    events=list(map(json.loads,f.read_bytes().splitlines()))
    def rows(k):return [r for r in events if r['kind']==k]
    turns=[];spent=0
    charge={r['turn']:r for r in rows('charge')}
    assert len(rows('delivery'))==n
    for i,delivery in enumerate(rows('delivery'),1):
        w=wire(i);r=json.loads((p/f'{i}.response').read_bytes())
        assert delivery['wire']==files[f'{i}.wire']
        ok=delivery['accepted_response']
        tokens=r.get('usage',{}).get('total_tokens')
        if ok:
            assert r.get('choices') and i in charge
            spent+=tokens
            assert spent==charge[i]['spent']
        else:
            assert i==n and i not in charge and 'error' in r
            assert not any(e['kind']=='dispatch' for e in events[events.index(delivery):])
        turns.append(dict(turn=i,accepted=ok,tokens=tokens,receipts=delivery['receipt_ids'],
                          tools=[t['function']['name'] for t in w.get('tools',[])]))
    a=data('a11.jsonl')
    a=a[next(i for i,r in enumerate(a) if r['terminal']):]
    start=a[0]['objects']['19']['xyz']
    def delta(r):return [round((v-w)*1000,5) for v,w in zip(r['objects']['19']['xyz'],start)]
    def paired(r):
        sides={g in (14,15) for g,b,ok in r['fingers'] if b==19 and ok and g in (14,15,16,17)}
        return len(sides)==2 and not r['objects']['19']['links']
    held=[r for r in a if paired(r)]
    dispatch=[r['execution'] for r in rows('dispatch')]
    effects=[(r['execution'],r['status']) for r in rows('g2_result') if r.get('execution') in dispatch]
    assert [x[0] for x in effects]==dispatch
    stats=dict(tag=tag,attempts=n,accepted=sum(t['accepted'] for t in turns),tokens=spent,
               max_paired_rise_mm=max((delta(r)[2] for r in held),default=None),
               net_mm=delta(a[-1]),steps=round(a[-1]['time']*20),
               terminal_links=a[-1]['objects']['19']['links'],terminal_paired=paired(a[-1]),
               status=[x[1] for x in effects],end=events[-1]['kind'])
    print(stats)
    (out/(tag+'.json')).write_text(json.dumps(dict(stats=stats,turns=turns,effects=effects,
           termination=events[-1],errors=rows('server_error')),indent=2))
