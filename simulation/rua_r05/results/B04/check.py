"""Offline audit of every arm. Invoked with simulation/ on PYTHONPATH."""
import json,sys,tarfile,hashlib,math,io
from pathlib import Path
import numpy as np
from r02_live import message

from r04_duplex import CUE_TASK
from r01_a11_guard import SIDE
from rua_r05.signal_history import one
from rua_r05.closure_status import inspect
from rua_r05.signal_trial import REVISION
base=Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest()

def pack():
    root=Path('runs').resolve()
    index={}
    with tarfile.open(base/'originals.tar.xz','x:xz',preset=2) as arc:
        for tag in REVISION:
            log=root/'r05-jobs'/(tag+'.log')
            run=Path(log.read_text().splitlines()[0])
            assert run.parent.resolve()==root.resolve()
            index[tag]=dict(run=run.name,files={})
            take={'0.npz','frame-20.npz','1.wire','2.wire','1.response','2.response',
                  'candidate-1.json','candidate-2.json','clock.jsonl','control/audit.jsonl',
                  'evaluation/a11.jsonl','config.json',one(run.glob('?'*32+'.jsonl')).name}
            for f in sorted([f for f in run.rglob('*') if f.is_file()]+[log,root/('g-attempt-'+tag)]):
                key=str(f.relative_to(root))
                present=run not in f.parents or str(f.relative_to(run)) in take
                index[tag]['files'][key]=[sha(f.read_bytes()),f.stat().st_size,present]
                if present:arc.add(f,arcname=key)
    (base/'index.json').write_text(json.dumps(index,indent=1))

def audit(run,tag,read):
    case,mode=REVISION[tag]
    cfg=json.loads(read('g-attempt-'+tag))
    assert cfg['mode']==mode and cfg['condition']==case and cfg['task']==CUE_TASK
    def raw(key):return read(run+'/'+key)
    def lines(k):return list(map(json.loads,raw(k).splitlines()))
    ev=lines(one(k for k in index[tag]['files'] if k.startswith(run+'/') and len(k.split('/')[1])==38 and k.endswith('.jsonl')).split('/')[1])
    closed=inspect(ev)
    assert closed['closed'] and not(closed['unknown'] or closed['locked'] or closed['pending_native_calls'])
    def event(k):return one(x for x in ev if x['kind']==k)
    c=event('consume_review')
    clock=lines('clock.jsonl')
    def at(step,k='sample'):return one(x for x in clock if x['step']==step and x['kind']==k)
    times={}
    for i,(packet,key) in enumerate([(event('queued_only')['packet'],'0.npz'),(c['packet'],'frame-20.npz')],1):
        wire=raw(f'{i}.wire');resp=raw(f'{i}.response')
        assert sha(wire)==packet['wire'] and sha(resp)==packet['response_sha'] and packet['http']==200
        assert packet==json.loads(raw(f'candidate-{i}.json')) and packet['source']['run']==run
        w=json.loads(wire);r=json.loads(resp);m=w['messages']
        call,=r['choices'][0]['message']['tool_calls']
        assert [call['id'],call['function']['name'],json.loads(call['function']['arguments'])]==packet['call']
        assert packet['call'][1]=='shift_world' and r['usage']['total_tokens']==packet['spent']
        assert r['usage']['prompt_tokens']==packet['audit']['expected'] and m[1]['content']==CUE_TASK
        with np.load(io.BytesIO(raw(key)),allow_pickle=False) as frame:
            assert message(dict(frame,velocity=np.zeros(3) if i==1 else frame['velocity']))==m[-1]
            if i==2:
                assert int(frame['capture_ns'])==packet['source']['capture_ns'] and int(frame['step'])==20
                assert packet['source']['evidence']=='sha256:'+sha(raw(key))
        if i==1:
            first=packet
        else:
            assert c['prior']==first['call'][1:] and json.dumps(c['prior']) in m[0]['content']
            second=packet
    assert c['mode']==mode
    n=c['step']; shift=event('resolved_shift'); result=event('shift_result')
    intent=one(e for e in ev if e['kind']=='g2_intent' and e['cid']==second['call'][0])
    assert intent['args']==shift['goal'] and shift['cid']==second['call'][0]
    assert not any(e.get('cid')==first['call'][0] for e in ev)
    audits=lines('control/audit.jsonl')
    cmd=one(x for x in audits if x['start']==n)
    delta=second['call'][2]['delta_m']
    assert math.dist([x+y for x,y in zip(at(n)['eef'],delta)],cmd['cmd']['xyz'])<1e-12
    dispatch=one(e for e in ev if e['kind']=='dispatch' and e['execution']==cmd['receipt']['execution'])
    assert dispatch['cmd']['xyz']==shift['goal']['xyz_m']
    assert cmd['end']==result['step'] and result['status']=='motion_completed'
    assert all('hold_steps' in x['cmd'] for x in audits if 81<=x['start']<n)
    ctrl=at(n+1,'input')
    times=dict(initial=first['ready_ns'],start=at(11,'input')['ns'],event=at(16,'renderer_change_after_sample')['ns'],
               capture=second['source']['capture_ns'],reader=second['source']['received_ns'],send=second['send_ns'],
               response=second['response_ns'],ready=second['ready_ns'],consume=c['ns'],dispatch=dispatch['wall_ns'],
               input=ctrl['ns'],sample=at(n+1)['ns'],end=at(cmd['end'])['ns'])
    assert list(times.values())==sorted(times.values())
    end=at(81)['ns']
    assert end<=c['boundary_ns']<=c['ns'] and (mode=='live')==(times['send']<end)
    assert ctrl['u'][0]*delta[0]>0
    post=[x for x in lines('evaluation/a11.jsonl') if x['time']>=at(81)['sim']]
    assert all(not x['objects']['19']['links'] and {SIDE[g] for g,b,ok in x['fingers'] if b==19 and ok}=={0,1} for x in post)
    def x(step):return one(r for r in post if r['terminal']==(step in (n,cmd['end'])) and r['time']==at(step)['sim'])['objects']['19']['xyz'][0]
    dx=[round(1000*(x(i)-x(n)),4) for i in range(n+1,cmd['end']+1)]
    return dict(tag=tag,run=run,code=cfg['code'],mode=mode,case=case,initial=first['call'][2],final=delta,
        prompt_sha=[first['wire'],second['wire']],elapsed_ns=times,lift_ns=end,
        ready_minus_lift_s=round((times['ready']-end)/1e9,5),ctrl_step=n+1,ctrl_x=ctrl['u'][0],
        response_by_step=next((x['step'] for x in clock if x['kind']=='sample' and x['ns']>=times['response']),None),
        actual_dx_mm=dx,steps=result['step'],tokens=first['spent']+second['spent'])

if __name__=='__main__':
    if sys.argv[1:]==['pack']:pack()
    index=json.loads((base/'index.json').read_bytes())
    with tarfile.open(base/'originals.tar.xz') as arc:
        data={m.name:arc.extractfile(m).read() for m in arc}
        assert {k:(sha(b),len(b)) for k,b in data.items()}=={k:(h,n) for row in index.values() for k,(h,n,x) in row['files'].items() if x}
        rows=[audit(index[k]['run'],k,data.__getitem__) for k in REVISION]
        assert len({r['prompt_sha'][0] for r in rows})==1
        for kind in ('cue','other'):
            assert len({r['prompt_sha'][1] for r in rows if r['case']==kind})==1
        def second(kind):
            return json.loads(data[next(r['run'] for r in rows if r['case']==kind)+'/2.wire'])
        w1,w2=second('cue'),second('other')
        images=[]
        for w in [w1,w2]:
            images.append([x.pop('image_url') for x in w['messages'][-1]['content'] if x['type']=='image_url'])
        assert w1==w2 and images[0]!=images[1]
        print(json.dumps(rows,indent=2))
