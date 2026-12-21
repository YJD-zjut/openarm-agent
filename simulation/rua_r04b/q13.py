"""Offline only. Use clocks, pixels and 3-D rays independently of the outcome text."""
import base64,hashlib,io,json,os,sys
from collections import Counter
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation
from rua_r04a.panda_files import archive

src,code=map(Path,sys.argv[1:])
out=Path(os.environ['R04_OUTPUT'])
digest=lambda a:hashlib.sha256(a.tobytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
cal=load(src/'camera151.json')
sys.path.insert(0,str(code))
from r01_a11_score import assess

def check(tag,last,high):
    p=src/'r03c_data'/tag
    files,n,wire,data=archive(p)
    def events(f):
        raw=f.read_bytes()
        assert hashlib.sha256(raw).hexdigest()==files[f.name]
        return list(map(json.loads,raw.splitlines()))
    e=events(next(p.glob('?'*32+'.jsonl')))
    packets={x['packet']:x for x in events(p/'source.jsonl')}
    rows=lambda k:[x for x in e if x['kind']==k]
    S={x['snapshot_id']:x for x in rows('sample')}
    inputs={r['turn']:r for r in rows('preflight')}
    deliveries={r['wire']:r for r in rows('delivery')}
    clk=events(p/'clock.jsonl')
    steps=[x for x in clk if x['kind']=='sample']
    assert [x['step'] for x in steps]==list(range(11,steps[-1]['step']+1))
    a=data('a11.jsonl')
    physical={round(x['time']*20):x for x in a if x['terminal']}
    grade=assess(a[a.index(physical[10]):],'19')
    assert load(p.with_suffix('.json'))['verdict'] is None
    assert max(physical)==steps[-1]['step']
    K,T=[np.array(cal['agentview_'+s]) for s in ('K','T')]
    metrics=[]
    for m in rows('metric'):
        r=m['result'];q=r['query'];s=S[q['snapshot_id']]['state']
        assert s['id']==r['state_id'] and s['time']==r['measured_sim_s']
        assert q['camera'] in ('agentview','robot0_eye_in_hand')
        uv=np.array([q['x'],q['y'],1.])
        def ray(pixel):
            return T[:3,3]+T[:3,:3]@np.linalg.solve(K,pixel)*r['axial_m']
        fixed=q['camera']=='agentview'
        v=ray(uv) if fixed else np.array(r['world_m'])
        delta=v-s['eef']
        tcp=Rotation.from_quat(s['quat']).inv().apply(delta)
        err=max(np.linalg.norm(x-r[k]) for k,x in [('world_m',v),('world_delta_m',delta),('tcp_delta_m',tcp)])
        assert err<1e-6
        alt=ray(uv+[.5,.5,0]) if fixed else v
        metrics.append(dict(ray_checked=fixed,step=s['steps'],query=q,error_m=err,point=v.tolist(),half_pixel_shift_m=(alt-v).tolist() if fixed else None,
                            rgbd_span_m=r['depth_span_m'],valid=r['valid_3x3'],warning=r['edge_or_missing']))
    seen={};tail=[];unique=set()
    for i in range(1,n+1):
        w=wire(i)
        rep=load(p/f'{i}.response')
        if i>last:
            assert steps[-1]['ns']<=inputs[i]['wall_ns']
            assert 'maintain_pose' in [t['function']['name'] for t in w['tools']]
            end=deliveries[inputs[i]['wire']]['wall_ns']
            tail.append(dict(turn=i,tools=[t['function']['name'] for t in rep['choices'][0]['message'].get('tool_calls') or []],
                    service_s=sum(rep['timings'][k] for k in ('prompt_ms','predicted_ms'))/1000,
                    request_to_delivery_s=(end-inputs[i]['wall_ns'])/1e9))
        for m in w['messages']:
            parts=m.get('content')
            if not isinstance(parts,list):continue
            try:sid=json.loads(parts[0]['text'])['snapshot']['snapshot_id']
            except (KeyError,ValueError,IndexError):continue
            urls=[x['image_url']['url'] for x in parts if x['type']=='image_url']
            if len(urls)!=2 or sid in seen:continue
            s=S[sid];st=s['state'];k=st['steps'];pkt=packets[s['source_index']]
            assert (pkt['last_step'],pkt['sim_time'])==(k,st['time'])
            pair=[]
            for name,url in zip(('agentview','robot0_eye_in_hand'),urls):
                im=np.asarray(Image.open(io.BytesIO(base64.b64decode(url.split(',')[1]))))
                assert im.shape==(384,384,3) and digest(im)==s['hashes'][name]
                assert digest(im[::-1])==pkt['hashes'][name+'_image']
                pair.append(im)
            key=tuple(pkt['hashes'][name+x] for name in ('agentview','robot0_eye_in_hand') for x in ('_image','_depth'))
            unique.add(key)
            if k in {10,high,max(physical)}:
                Image.fromarray(np.hstack(pair)).save(out/f'{tag}-{k}.png')
            seen[sid]=dict(turn=i,step=k,packet=s['source_index'],source_hashes=key,
                          signal=pair[0][215,145].tolist(),target_region=pair[0][225,210].tolist())
    assert set(seen)==set(S)
    bystep={}
    for s in S.values():
        assert bystep.setdefault(s['state']['steps'],s['hashes'])==s['hashes']
    t=(e[-1]['wall_ns']-steps[-1]['ns'])/1e9
    print(tag,grade,'samples/unique',len(seen),len(unique),'tail',len(tail),'wall',round(t,2),'service',round(sum(x['service_s'] for x in tail),2),Counter(t for x in tail for t in x['tools']))
    print('errors_m',max(x['error_m'] for x in metrics),'half_pixel_mm',1000*max(np.linalg.norm(x['half_pixel_shift_m']) for x in metrics if x['ray_checked']),
          'largest_span_mm',1000*max(x['rgbd_span_m']for x in metrics),'missing_flag',sum(x['warning'] for x in metrics))
    print('pixel at first/high/end',[(r['step'],r['target_region'],r['signal'])for r in seen.values() if r['step'] in (10,high,max(physical))][:3])
    (out/(tag+'.json')).write_text(json.dumps(dict(old_verdict=None,assess=grade,metrics=metrics,frames=seen,after=tail,wall_after_s=t),indent=2))
check('R04S151',51,190)
check('R04S152',33,150)
