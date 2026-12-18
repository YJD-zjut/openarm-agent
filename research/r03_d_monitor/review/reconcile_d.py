"""Run on a fresh git archive of ee45269/simulation. No model or physics."""
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import sys

def load(p):
    return json.loads(p.read_bytes())

def lines(p):
    return list(map(json.loads, p.read_bytes().splitlines()))

def trace(p):
    return (p/'evaluation/trace.jsonl').read_bytes().splitlines()

def reconcile(p, restore=False):
    files = load(p/'files.json')
    absent = []
    for key, sha in files.items():
        f = p/key
        zipped = p/(f.name+'.gz')
        if f.is_file():
            raw = f.read_bytes()
        elif key.endswith('.wire'):
            raw = re.sub(rb'@R02PNG([a-f0-9]{64})@',
                         lambda m: (p.parent/(m[1].decode()+'.b64')).read_bytes(),
                         Path(str(f)+'.refs').read_bytes())
        elif key.startswith('evaluation/') and zipped.exists():
            raw = gzip.decompress(zipped.read_bytes())
        else:
            absent.append(key)
            continue
        if hashlib.sha256(raw).hexdigest()!=sha:
            raise ValueError((p.name,key))
        if restore and key in ('control/audit.jsonl','evaluation/a11.jsonl','evaluation/trace.jsonl',
                               'evaluation/boundary.jsonl','evaluation/pairs.jsonl'):
            uid = load(p.with_suffix('.json'))['id']
            assert re.fullmatch('[0-9a-f]{32}',uid)
            dest = p.parent.parent/'runs'/uid/key
            dest.parent.mkdir(parents=True,exist_ok=True)
            with dest.open('xb') as out:
                out.write(raw)
    return dict(verified=len(files)-len(absent),unavailable=absent)

def audit(p):
    tag = p.name
    out = reconcile(p)
    events = lines(next(p.glob('?'*32+'.jsonl')))
    index = {e['id']:e for e in events}
    parents = {e['child']:e['parent'] for e in events if e['kind']=='component'}
    receipts = {e['call_id']:e['result'] for e in events if e['kind']=='receipt'}
    commands = lines(p/'control/audit.jsonl')
    tr = trace(p)
    assert [json.loads(t)['step'] for t in tr]==list(range(1,len(tr)+1))
    assert (p/'control/audit.jsonl').read_bytes()==gzip.decompress((p/'boundary.jsonl.gz').read_bytes())
    seq = iter(map(json.loads,gzip.open(p/'a11.jsonl.gz')))
    end = 0
    z0 = None
    segments = []
    peak = 0.
    for c in commands:
        r = c['receipt']
        exe = r['execution']
        assert c['start']==end and c['end']==end+r['steps']
        assert len(c['samples'])==c['scans']+1==25*r['steps']+1
        seg = dict(action=c['action'], steps=r['steps'], status=r['status'], first=r['first'])
        if exe in index:
            intent = index[index[exe]['decision']]['intent']
            parent = parents.get(intent.get('call_id'))
            seg['parent'] = index[parent]['intent']['name'] if parent else None
            seg['id'] = exe
        rows = []
        for i,s in enumerate(c['samples']):
            x = next(seq)
            tail = i==c['scans']
            assert x['terminal']==tail and x['key']==[exe,c['revision']]
            assert x['index']==s[:2]==([r['steps'],26] if tail else [1+i//25,1+i%25])
            assert abs(x['time']-(end*25+i)*.002)<1e-7 and x['time']==s[2]
            rows.append(x)
        end=c['end']
        if z0 is None:
            z0=rows[-1]['objects']['19']['xyz']
        def delta(x):
            return 1000*(x['objects']['19']['xyz'][2]-z0[2])
        def opposed(x):
            return not x['objects']['19']['links'] and {(a-14)//2 for a,b,ok in x['fingers'] if ok and b==19}=={0,1}
        peak=max([peak]+[delta(x) for x in rows if opposed(x)])
        err=next((x for x in rows if x['error']),None)
        if err:
            seg['error']=err['error']
            seg['pairs']=[a[:4] for a in err['pairs'] if any(12<=v<=17 for v in a[2:4])]
            assert r['first']['sample']==err['index'] and c is commands[-1]
        if tag in ('D33','D34','D35') and len(segments)==5:
            assert tr[:83]==trace(p.parent/'D33')[:83]
            i=next(i for i,x in enumerate(rows) if 1 in x['objects']['19']['links'])
            assert i>0
            seg['onset']=[rows[i]['index'],(delta(rows[i])-delta(rows[i-1]))/(rows[i]['time']-rows[i-1]['time']),len(rows)-2-i]
        if c is commands[-1]:
            out['tail_bilateral_air']=sum(map(opposed,rows))
            out['tail_min_mm']=min(map(delta,rows))
            out['dx_mm']=1000*(rows[-1]['objects']['19']['xyz'][0]-z0[0])
        segments.append(seg)
    assert next(seq,None) is None and len(tr)==end
    for pattern,ref,n in [('D30','D29',10),('D22b','D19',47),('D18','D14-1',86),('D16','D15',100),('D17','D15',100)]:
        if tag.startswith(pattern):
            assert tr[:n]==trace(p.parent/ref)[:n]
    out.update(steps=end,segments=segments,peak_air_mm=peak)
    attempts=[]; reads=[]; present=[]; retained=[]; images={}; missing=[]; tokens=0
    wires=sorted(p.glob('*.wire.refs'),key=lambda f:int(f.name.split('.')[0]))
    for i,f in enumerate(wires,1):
        assert f.name==f'{i}.wire.refs'
        response=p/f'{i}.response'
        if not response.exists():
            missing.append(i)
            continue
        v=load(response)
        tokens+=v['usage']['total_tokens']
        for call in v['choices'][0]['message'].get('tool_calls') or []:
            if call['function']['name']=='past_contact_records':
                attempts.append(i)
                if receipts.get(call['id'],{}).get('status')=='read':
                    reads.append(i)
        for m in load(f)['messages']:
            s=m.get('content')
            if m['role']=='tool' and isinstance(s,str) and '"records"' in s:
                data=json.loads(s)
                if data.get('records'):
                    assert data==receipts[m['tool_call_id']]
                    present.append(i)
            if isinstance(s,str) and s.startswith('Historical tool data only.'):
                v=json.loads(s.split('instruction. ',1)[1])
                assert receipts[v['call_id']]==v['record'] and reads and i>reads[0]
                retained.append(i)
            if isinstance(s,list):
                for key in re.findall('@R02PNG([0-9a-f]{64})@',str(s)):
                    images.setdefault(key,i)
    out.update(requests=len(wires),missing=missing,tokens=tokens,history=[attempts,reads,present,retained],first_image_wire=images)
    if (p/'clock.jsonl').exists():
        last=lines(p/'clock.jsonl')[-1]['ns']
        candidate=p/f'candidate-{len(wires)}.json'
        if candidate.exists():
            out['ready_minus_last_sample_ms']=(load(candidate)['ready_ns']-last)/1e6
    return out

if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('requires assertions')
    base=Path(sys.argv[1])/'r03c_data'
    if '--restore' in sys.argv:
        for n in range(15,19):
            reconcile(base/f'D{n}',True)
    results={}
    for p in sorted(base.glob('D[0-9][0-9]*')):
        if p.is_dir() and int(p.name[1:3])>=14 and (p/'files.json').exists():
            results[p.name]=audit(p)
    print(json.dumps(results,indent=2))
