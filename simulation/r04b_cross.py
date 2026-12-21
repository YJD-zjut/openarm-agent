"""Offline cross-read of Monitor RB21/RB26; no imports from producer."""
import sys,json,tarfile,hashlib,io
from pathlib import Path
import numpy as np

def runs(path):
    index={k:(h,int(n)) for h,n,k in (s.split('\t') for s in (path/'index.tsv').read_text().splitlines())}
    data={}
    with tarfile.open(path/'evidence.tar.xz') as t:
        for f in t:
            assert f.isfile()
            _,key,name=f.name.split('/')
            b=t.extractfile(f).read()
            assert (hashlib.sha256(b).hexdigest(),len(b))==index.pop(f.name)
            data.setdefault(key,{})[name]=json.loads(b) if name.endswith('.json') else b
    print(path.name,'indexed files outside compact bundle',len(index))
    return data

def measure(key,r):
    import base64
    cfg=r['config.json']
    target,=['block'+str(j) for j,o in enumerate(cfg['objects']) if o[3]=='yellow']
    a=np.load(io.BytesIO(r['physics.npz']),allow_pickle=False)
    pos=r['layout.json'][target]
    xyz=a['qpos'][:,pos:pos+3]
    assert len(xyz)==len(r['contacts.json']) and np.all(np.diff(a['time'])>0)
    def neighbors(pairs):
        return {b if a==target else a for a,b in pairs if target in (a,b)}
    sides={'openarm_right_'+s+'_finger_collision' for s in ['right','left']}
    tail=list(map(neighbors,r['contacts.json'][-100:]))
    result=dict(run=key,final_lift_mm=round(1000*(xyz[-1,2]-xyz[40,2]),5),
                bilateral_free=sum(sides<=s and 'front_table' not in s for s in tail),
                table=sum('front_table' in s for s in tail),
                operations=[o.get('reason') or o['status'] for o in r['operations.json']])
    if 'zone' in cfg:
        result['zone_error_mm']=round(1000*np.linalg.norm(xyz[-1,:2]-cfg['zone']),6)
        lower,=[s for s in r['stages.json'] if s['label']=='lower']
        result['last_sample_before_lower_end_ms']=round(1000*(lower['finished_time']-max(t for t in a['time'] if t<=lower['finished_time'])),5)
        result['requested_lower_z_m']=lower['nominal_tcp'][2][3]
        result['actual_lower_z_m']=lower['actual_tcp'][2][3]
    if '0.request.json' in r:
        n=sum(f.endswith('.response.json') for f in r)
        responses=[r[f'{i}.response.json'] for i in range(n)]
        requests=[r[f'{i}.request.json']['messages'] for i in range(n)]
        result['tokens']=sum(v['usage']['total_tokens'] for v in responses)
        assert len({v['client_request_id'] for v in responses})==n
        if n==31:
            def choice(i):
                call,=responses[i]['choices'][0]['message']['tool_calls']
                ret=requests[i+1][-1]
                assert ret['role']=='tool' and ret['tool_call_id']==call['id']
                return json.loads(call['function']['arguments']),json.loads(ret['content'])
            ask,options=choice(26)
            act,feedback=choice(27)
            last=r['operations.json'][-1]
            assert ask['fit_wrist'] and ask['snapshot_id']==last['observation_before']
            assert act==last['intent'] and act['preview_id'] in {o['preview_id'] for o in options['options'] if o['extra_inspection_move']}
            assert feedback['attempt_id']==last['attempt_id'] and last['status']==feedback['status']=='completed'
            result['final_stages']=[s['label'] for s in r['stages.json'][-4:]]
        elif n==11:
            frames={}
            for f,b in r.items():
                if not f.endswith('.png'):continue
                t=r[f[:32]+'.body.json']['measurement']['time_s']
                delivered=[i for i,x in enumerate(requests) if base64.b64encode(b).decode() in str(x)]
                frames.setdefault(round(t,4),[]).append(delivered)
            result['first_wire_by_time']={t:[min(x,default=None) for x in v] for t,v in frames.items()}
            result['transitions']=[round(json.loads(l)['t'],4) for l in r['fixture.jsonl'].splitlines()]
            internal,=[k[:32] for k,v in r.items() if k.endswith('.body.json') and
                       result['transitions'][0]<v['measurement']['time_s']<result['transitions'][1]]
            result['internal_surface']=r[internal+'.surfaces.json']['d415'][0]['rgb']
            result['id_in_wire']=any(internal in str(x) for x in requests)
    return result

if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    p=Path(sys.argv[1])
    print((p/'ref').read_text().strip())
    for group in ['RB21','RB26']:
        for key,r in runs(p/group).items():print(json.dumps(measure(key,r)))
