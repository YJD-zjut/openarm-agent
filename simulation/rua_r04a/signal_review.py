"""Independent archive-only check. No model calls, simulator imports or peer graders."""
import base64,gzip,hashlib,io,json,os,sys
from pathlib import Path
import numpy as np
from PIL import Image
from rua_r04a.panda_files import archive

root=Path(sys.argv[1])
out=Path(os.environ['R04_OUTPUT'])
sha=lambda b:hashlib.sha256(b).hexdigest()
read=lambda p:json.loads(p.read_bytes())
cal=read(root/'camera151.json')
def review(tag):
    p=root/'r03c_data'/tag
    fs,n,wire,data=archive(p)
    def raw(name):
        b=(p/name).read_bytes()
        assert sha(b)==fs[name],name
        return b
    log=next(p.glob('?'*32+'.jsonl'))
    ev=list(map(json.loads,raw(log.name).splitlines()))
    byid={r['id']:r for r in ev}
    events=lambda k:[e for e in ev if e['kind']==k]
    assert len(byid)==len(ev)
    samples={r['snapshot_id']:r for r in events('sample')}
    observed={e['snapshot']:e['steps'] for e in events('observation')}
    inputs={r['turn']:r for r in events('preflight')}
    delivered={r['wire']:r for r in events('delivery') if r['accepted_response']}
    assert len(inputs)==len(delivered)==n
    a=data('a11.jsonl')
    segments=data('boundary.jsonl')
    assert gzip.decompress((p/'boundary.jsonl.gz').read_bytes())==raw('control/audit.jsonl')
    states={}
    for j,(r,q) in enumerate(zip(a,data('pairs.jsonl'),strict=True)):
        assert [r[k] for k in ('key','index','terminal','time')]==q[:4]
        assert not r['error']
        if r['terminal']:states[round(r['time']*20)]=r
    assert list(states)==[b['end'] for b in segments]
    loads=list(map(json.loads,gzip.decompress(raw('evaluation/loads.jsonl.gz')).splitlines()))
    trace=raw('evaluation/trace.jsonl').splitlines()
    assert len(loads)==sum(b['scans'] for b in segments)==25*len(trace)
    obj=lambda r:r['objects']['19']
    z0=obj(states[10])['xyz'][2]
    def held(r):
        g={g for g,b,ok in r['fingers'] if ok and b==19}
        return bool(g&{14,15} and g&{16,17} and not obj(r)['links'] and obj(r)['clearance']>0 and obj(r)['xyz'][2]-z0>.03)
    lift=next(k for k in states if held(states[k]))
    first=next(r for r in reversed(a) if not held(r))
    start=a[a.index(first)+1]['time']
    def project(r,num):
        xyz=np.r_[r['objects'][str(num)]['xyz'],1]
        uv=cal['agentview_K']@np.linalg.solve(cal['agentview_T'],xyz)[:3]
        assert uv[2]>0
        return np.rint(uv[:2]/uv[2]).astype(int).tolist()
    pictures={};calls={};usage={};prompt=None;last_hash=None;novel=[];ledger=[]
    for i in range(1,n+1):
        w=wire(i)
        if prompt is None:prompt=w['messages'][1]['content']
        digest=fs[f'{i}.wire']
        assert digest==inputs[i]['wire'] and inputs[i]['wall_ns']<=delivered[digest]['wall_ns']
        rep=read(p/f'{i}.response')
        usage[i]=rep['usage']['total_tokens']
        response=rep['choices'][0]['message']
        for c in response.get('tool_calls',[]):
            assert c['id'] not in calls
            calls[c['id']]=(i,c['function'])
        for m in w['messages']:
            parts=m.get('content')
            if not isinstance(parts,list):continue
            try:meta=json.loads(parts[0]['text']);sid=meta['snapshot']['snapshot_id']
            except (KeyError,ValueError,IndexError):continue
            urls=[x['image_url']['url'] for x in parts if x['type']=='image_url']
            if len(urls)!=2:continue
            s=samples[sid];step=observed[sid]
            assert s['wall_ns']<=inputs[i]['wall_ns']
            assert step==s['state']['steps']==meta['body']['steps']
            assert s['state']['contact_checks']==meta['body']['contact_checks']
            keys=[sha(x.encode()) for x in urls]
            if sid in pictures:
                assert keys==pictures[sid]['hashes']
                continue
            for k,v in cal.items():assert sha(np.asarray(v).tobytes())==s['hashes'][k]
            images=[]
            for name,url in zip(['agentview','robot0_eye_in_hand'],urls,strict=True):
                rgb=np.asarray(Image.open(io.BytesIO(base64.b64decode(url.split(',')[1],validate=True))))
                assert sha(rgb.tobytes())==s['hashes'][name]
                images.append(rgb)
            if keys!=last_hash:novel.append(i)
            last_hash=keys
            x,y=project(states[step],21)
            assert 2<=x<images[0].shape[1]-2 and 2<=y<images[0].shape[0]-2
            pictures[sid]=dict(step=step,turn=i,hashes=keys,pixel=[x,y],rgb=np.median(images[0][y-2:y+3,x-2:x+3],axis=(0,1)).tolist(),
                cube_projection=project(states[step],19),body=meta['body']['contact_checks'],gap=meta['body']['gap_m'])
            if i==n or step==len(trace):
                Image.fromarray(np.hstack(images)).save(out/(tag+'-final.png'))
    assert response['content']==events('answer')[-1]['text']
    print(tag,n,sum(usage.values()),'frames',len(pictures),'novel',novel,'lift',lift)
    first_high=next(v for v in pictures.values() if v['step']>=lift)
    receipts={r['call_id']:r for r in events('receipt')}
    for d,b in zip(events('dispatch'),segments[1:],strict=True):
        execution=byid[d['execution']]
        intent=byid[execution['decision']]['intent']
        cid=intent['call_id']
        turn,fn=calls[cid]
        assert b['receipt']['execution']==execution['id'] and d['cmd']==b['cmd']
        assert delivered[fs[f'{turn}.wire']]['wall_ns']<=d['wall_ns']<=receipts[cid]['wall_ns']
        assert receipts[cid]['result']['execution']==execution['id']
        ref=None
        if fn['name']=='execute_plan':
            ref=json.loads(fn['arguments'])['ref']
            plan,=[r for r in events('workspace_plan') if r['record']['ref']==ref]
            assert plan['record']['args']['xyz_m']==d['cmd']['xyz']
            assert plan['wall_ns']<=inputs[turn]['wall_ns']
        r=states[b['end']]
        ledger.append(dict(turn=turn,tool=fn['name'],ref=ref,step=b['end'],action=r['action'],
             held=held(r),rise_mm=1000*(obj(r)['xyz'][2]-z0),clearance_mm=1000*obj(r)['clearance'],
             dx_mm=1000*(obj(r)['xyz'][0]-obj(states[lift])['xyz'][0]),
             touching=sum(any(y==19 for x,y,z in t['fingers']) for t in a if t['key'][0]==execution['id'])))
    tail=ledger[-1]['turn']
    assert not ev[-1]['locked'] and not ev[-1]['unknown']
    refs=json.JSONDecoder().raw_decode(w['messages'][2]['content'].partition('record. ')[2])[0]
    measures=[r['measured_surface_only_not_center'] for r in refs if 'measured_surface_only_not_center' in r]
    final=list(pictures.values())[-1]
    print('high/last',first_high['turn'],first_high['step'],first_high['rgb'],final['step'],final['cube_projection'],final['body'],final['gap'])
    print('actions',[(v['turn'],v['step'],v['tool'],v['ref'],v['touching'],round(v['dx_mm'],2)) for v in ledger])
    print('above_s',a[-1]['time']-start,'tail',n-tail,sum(v for i,v in usage.items() if i>tail),'last',ledger[-1])
    print('references',[(v['measured_sim_s'],round(v['world_m'][2],5)) for v in measures])
    (out/(tag+'.json')).write_text(json.dumps(dict(prompt=prompt,frames=pictures,ledger=ledger,
        references=measures,answer=response['content'],usage=usage,continuous_s=a[-1]['time']-start),indent=2))
    return prompt,next(iter(pictures.values()))['hashes']
if __name__=='__main__':
    assert review('R04S151')==review('R04S152')
