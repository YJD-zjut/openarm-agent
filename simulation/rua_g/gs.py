"""Independent archived run checker, no model, simulator or Scientist scorer."""
from pathlib import Path
import gzip, json, hashlib, re, sys, math
from collections import Counter
if not __debug__:raise RuntimeError('enable assertions')
sha=lambda b:hashlib.sha256(b).hexdigest()


def audit(tag):
    d=Path('r03c_data')/tag
    read=lambda key:json.loads((d/key).read_bytes())
    lines=lambda key:list(map(json.loads,(d/key).read_bytes().splitlines()))
    gz=lambda key:list(map(json.loads,gzip.open(d/key)))
    files=read('files.json')
    absent=[]
    wires={}
    for k,h in files.items():
        p=d/k
        if k.endswith('.wire'):
            raw=re.sub(rb'@R02PNG([0-9a-f]{64})@',lambda m:(d.parent/(m[1].decode()+'.b64')).read_bytes(),(d/(k+'.refs')).read_bytes())
            wires[int(p.stem)]=json.loads(raw)
        elif p.exists():raw=p.read_bytes()
        elif (d/(p.name+'.gz')).exists():raw=gzip.decompress((d/(p.name+'.gz')).read_bytes())
        else:
            absent.append(k)
            continue
        assert sha(raw)==h,k
    print(tag,'manifest',len(files),'missing',Counter(Path(x).suffix for x in absent))
    log=lines(next(d.glob('?'*32+'.jsonl')).name)
    group=lambda k:[e for e in log if e['kind']==k]
    send=group('dispatch')
    if wires and not group('g_boundary') and not group('g_current'):
        assert not group('matched_prefix') and all(e['source']=='self' for e in group('decision'))
        assert all(not e.get('report_only') for e in log)
        assert len(wires)==len(group('preflight'))
        completed=len(group('delivery'))
        assert completed==len(group('charge'))
        assert len(wires)==completed+(tag in ('GS02','G2S01'))
        tokens=0
        calls=[]
        receipts=[e['call_id'] for e in group('receipt')]
        seen=set()
        reserve=None
        duration=0
        for i in range(1,len(wires)+1):
            w=wires[i]
            p=group('preflight')[i-1]
            if i>completed:
                assert log[-1]==p and p['wire']==files[str(i)+'.wire'] and p['spent']==tokens
                assert not (d/f'{i}.response').exists() and f'{i}.response' not in files
                print('preflight only, cost unknown',i)
                break
            delivery=group('delivery')[i-1]
            assert delivery['accepted_response'] and files[str(i)+'.wire']==p['wire']==delivery['wire']
            seen.update(delivery['receipt_ids'])
            assert tokens==p['spent'] and p['expected']+w['max_tokens']<=32768
            if reserve is None and tokens+p['expected']+w['max_tokens']>320000:reserve=i
            r=read(str(i)+'.response')
            tokens+=r['usage']['total_tokens']
            assert tokens==group('charge')[i-1]['spent']
            duration+=r['timings']['prompt_ms']+r['timings']['predicted_ms']
            functions={t['function']['name'] for t in w['tools']}
            m=r['choices'][0]['message']
            names=[]
            for c in m.get('tool_calls',[]):
                name=c['function']['name']
                assert name in functions
                calls.append(c['id'])
                names.append(name)
            assert not any(key in json.dumps(w['messages']) for key in ['solve_z_N','evaluation/trace','peak_opposed_air_m','balance_N'])
            print(i,tokens,len(functions),','.join(names) or 'text')
        print('tokens, inference_s, old cut',tokens,duration/1000,reserve)
        print('calls, unique, receipts, no receipt, not delivered',len(calls),len(set(calls)),len(receipts),len(set(calls)-set(receipts)),len(set(receipts)-seen))
        assert len(calls)==len(set(calls))
        print('remaining steps wording', 'remaining steps' in json.dumps(wires[1]['tools']))
    ctrl=lines('control/audit.jsonl')
    trace=lines('evaluation/trace.jsonl')
    if tag=='GS06':
        assert (d/'evaluation/trace.jsonl').read_bytes()==(d.parent/'FS55/evaluation/trace.jsonl').read_bytes()
        print('trace identical to FS55')
    if tag=='GS05':
        print('peak joint4 rad',max(row['state'][4] for row in trace))
        assert ctrl[1]['cmd']==ctrl[2]['cmd'] and len(ctrl)==3
        for segment in ctrl[1:]:
            print('end46 to target mm',1000*math.dist(segment['end46']['eef'],segment['cmd']['xyz']))
    assert gzip.decompress((d/'boundary.jsonl.gz').read_bytes())==(d/'control/audit.jsonl').read_bytes()
    assert len(ctrl)==len(send)+1==len(group('authorized'))+1
    for auth,ex,s,b in zip(group('authorized'),group('execution'),send,ctrl[1:],strict=True):
        assert auth['decision']==ex['decision']
        assert s['execution']==ex['id']==b['receipt']['execution'] and s['cmd']==b['cmd']
        expected=dict(auth['target'])
        if 'hold_steps' in s['cmd']:
            intent=next(e['intent'] for e in group('decision') if e['id']==auth['decision'])
            assert intent['name']=='maintain_pose' and expected['reference']==intent['args']['reference']
            expected['hold_steps']=intent['args']['steps']
            assert b['end']-b['start']==expected['hold_steps']
        assert all(expected[k]==v for k,v in s['cmd'].items())
    for e in group('refused'):
        assert not any(x['decision']==e['decision'] for x in group('authorized'))
        print('no authorization',e['reason'])
    for e in group('receipt'):
        r=e['result']
        if isinstance(r,dict) and r.get('status')=='partial' and 'target_minus_actual_world_m' in r:
            print('receipt residual mm rad',math.hypot(*r['target_minus_actual_world_m'])*1000,r['rotation_error_rad'])
    for i,e in enumerate(log):
        if e['kind']=='isolated':
            assert not any(r['kind'] in ('dispatch','authorized') for r in log[i+1:])
    rows=gz('a11.jsonl.gz')
    if tag in ('GS02','G2S01'):
        import zlib
        z=zlib.decompressobj(31)
        decoded=z.decompress((d/'evaluation/loads.jsonl.gz').read_bytes())
        complete,fragment=decoded.rsplit(b'\n',1)
        assert not z.eof and fragment
        data=list(map(json.loads,complete.splitlines()))
        print('incomplete gzip, timestamp prefix',len(data),'fragment bytes',len(fragment),'missing solves',len(trace)*25-len(data))
    else:
        data=gz('evaluation/loads.jsonl.gz')
        assert len(trace)*25==len(data)
    scans=[x for x in rows if not x['terminal']]
    assert len(trace)*25==len(scans)==sum(x['scans'] for x in ctrl)
    print('dispatches, steps, scans',len(send),len(trace),len(scans),'end',log[-1]['kind'],log[-1].get('locked'),log[-1].get('unknown'))
    prev=None
    def force(b):
        return tuple(round(sum(c['force_N'][2] for c in b['contacts'] if c['role']==role and c['force_N'] is not None),7) for role in ('hand','table'))
    first=False
    assert not any(a['error'] for a in scans[len(data):])
    for a,b in zip(scans[:len(data)],data,strict=True):
        assert a['time']==b['solve_s']
        if a['error'] and not first:
            print('first',a['index'],a['error'],a['time'],'previous',prev)
            print('alarm',a['objects']['19']['clearance']*1000,force(b),'last solve',force(data[-1]))
            first=True
        prev=a['objects']['19']['clearance']*1000,force(b)
    terminals=[r for r in rows if r['terminal']]
    assert len(terminals)==len(ctrl)
    for a,x in zip(ctrl,terminals):
        o=x['objects']['19']
        print('step',a['end'],x['action'],a['receipt']['status'],'supported flag, links, pad count, clearance_mm',x['facts']['supported'],o['links'],len(x['fingers']),round(o['clearance']*1000,5))
    obj=lambda r:r['objects']['19']
    base=obj(terminals[0])['xyz']
    def held(r):
        return not obj(r)['links'] and {g>=16 for g,k,ok in r['fingers'] if ok and k==19 and 14<=g<=17}=={True,False}
    if tag in ('GS03','GS04'):
        assert all(map(held,scans[-300:]))
        print('last 300 scans held')
    print('peak lift mm, end displacement mm',max((1000*(obj(r)['xyz'][2]-base[2]) for r in rows if held(r)),default=None),[1000*(a-b) for a,b in zip(obj(rows[-1])['xyz'],base)])
    print('isolation events',len(group('isolated')),'unverified_ack',len(group('unverified_ack')))
    if group('isolated') and wires:
        print('isolation actually provided on turns',[i for i,w in wires.items() if 'No further commands' in json.dumps(w['messages'])])


for name in sys.argv[1:]:
    audit(name)
