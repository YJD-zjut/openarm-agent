"""Independent reader for R04S11-19. Rehydrate and hash both original requests."""
import gzip, hashlib, json, os, re, sys
from pathlib import Path

root=Path(os.environ['OPENARM_SIM_ROOT'])/'R04M-sources'/sys.argv[1]
data=root/'r03c_data'
def sha(x):return hashlib.sha256(x).hexdigest()
def rows(p):return list(map(json.loads,p.read_bytes().splitlines()))
def call(reply):
    calls=reply['choices'][0]['message'].get('tool_calls') or []
    if not calls:return None
    c,=calls
    f=c['function']
    return [c['id'],f['name'],json.loads(f['arguments'])]


def check(summary):
    p=data/summary['tag']
    files=json.loads((p/'files.json').read_bytes())
    raw,=p.glob('?'*32+'.jsonl')
    logs=rows(raw)
    consume,=[x for x in logs if x['kind']=='consume_review']
    packet=json.loads((p/'candidate-2.json').read_bytes())
    assert packet==consume['packet']
    assert sha((p/'1.wire.refs').read_bytes())==summary['first_wire'] and sha((p/'2.wire.refs').read_bytes())==summary['second_wire']
    for f in [raw,p/'candidate-2.json',p/'clock.jsonl',p/'source.jsonl']:
        assert sha(f.read_bytes())==files[f.name],f
    replies=[]
    for k in ('1','2'):
        req=re.sub(rb'@R02PNG([a-f0-9]{64})@',lambda m:(data/(m[1].decode()+'.b64')).read_bytes(),
                   (p/(k+'.wire.refs')).read_bytes())
        reply=(p/(k+'.response')).read_bytes()
        assert sha(req)==files[k+'.wire'] and sha(reply)==files[k+'.response'],p
        replies.append(json.loads(reply))
    assert sha(req)==packet['wire'] and sha(reply)==packet['response_sha']
    assert call(replies[0])[1:]==consume['prior'] and call(replies[1])==packet['call']
    assert sum(r['usage']['total_tokens'] for r in replies)==summary['tokens']
    src=packet['source']
    assert src['step']==20 and src['evidence']=='sha256:'+files['frame-20.npz']
    clocks=rows(p/'clock.jsonl')
    t={(e['kind'],e['step']):e['ns'] for e in clocks}
    assert len(t)==len(clocks)
    assert t['input',20]<=src['capture_ns']<=t['sample',20]<=src['received_ns']<=packet['send_ns']<=packet['response_ns']<=packet['ready_ns']<=consume['ns']
    assert t['sample',81]<=consume['boundary_ns']<=consume['ns']
    n=consume['step']
    out=[e for e in logs[logs.index(consume)+1:] if e['kind']=='dispatch']
    assert len(out)==int(packet['call'] is not None)
    if out:assert consume['ns']<=out[0]['wall_ns']<=t['input',n+1]
    segments=rows(p/'control/audit.jsonl')
    last=0
    for seg in segments:
        assert seg['start']==last
        assert [s[:2] for s in seg['samples']]==[[i,j] for i in range(1,seg['end']-last+1) for j in range(1,26)]+[[seg['end']-last,26]]
        assert all(abs(s[2]-.002*(last*25+i))<1e-7 for i,s in enumerate(seg['samples']))
        last=seg['end']
    with gzip.open(p/'a11.jsonl.gz') as f:
        term=[x for x in map(json.loads,f) if x['terminal']]
    assert len(segments)==len(term)
    points={s['end']:v for s,v in zip(segments,term)}
    def held(k):
        fingers={g for g,b,ok in points[k]['fingers'] if b==19 and ok}
        return bool(fingers & {14,15} and fingers & {16,17} and not points[k]['objects']['19']['links'])
    dx=1000*(points[last]['objects']['19']['xyz'][0]-points[n]['objects']['19']['xyz'][0])
    assert abs(dx-summary['dx_mm'])<1e-7 and [held(n),held(last)]==summary['opposed_air']
    print(p.name,consume['mode'],'ready ms vs sample81',round((packet['ready_ns']-t['sample',81])/1e6,2),
          'consume step',n,'end',last,'dispatch',len(out),'dx mm',round(dx,3),'endpoints',held(n),held(last))


for row in json.loads((root/('R04_clear.json' if sys.argv[1]=='53c5eeb' else 'R04_exp02.json')).read_bytes()):check(row)
