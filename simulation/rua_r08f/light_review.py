"""Closed studies only. Link decision, captured image, start-relative effect & side timing."""
from pathlib import Path
import json
import lzma
from hashlib import sha256

from PIL import Image
import numpy as np
from rua_r08m.effects import solve,read
from rua_r08m.foundation.indicator import WINDOW


def row(tag, *, delivery=False):
    root=Path(__file__).resolve().parent/('OF'+tag)
    h=read(root/'report.json')
    d=Path('runs')/h['run']
    b=h['binding']
    config=read(d/'fixture_config.json')
    task=next(m['content'] for m in read(d/'0.request.json')['messages']
              if m['role']=='user' and isinstance(m['content'],str))
    assert [sha256(task.encode()).hexdigest()]==b['instruction_sha']
    assert 'initially blue cube' in task and (delivery or 'longer yellow box' in task)
    interval=WINDOW
    if delivery:
        from .routing import PROFILES,question,window
        interval=window(b['fixture'])
        assert task==question(b['fixture'])
        b=dict(b,fixture=PROFILES[b['fixture']])
    assert config['case']==b['fixture'] and config['interval_s']==list(interval)
    assert config['geom']==('block0' if b['fixture']=='unrelated' else 'block1')
    with lzma.open(root/'frames.json.xz') as io:
        frames=json.load(io)
    assert not frames['extra_or_incomplete_archives']
    sequence=frames['intervals']
    events=frames['scene_log']
    if events:
        assert all(abs(v['sim_s']-t)<1e-8 for v,t in zip(events,interval))
        assert (events[0]['current']!=events[0]['prior'])==(b['fixture']!='steady')
        if len(events)>1:
            assert events[0]['prior']==events[1]['current']
    decision=[]
    for op,frame in zip(h['operations'],sequence,strict=True):
        assert op['attempt']==frame['attempt']
        sid=op.get('side',{}).get('turn')
        early=op.get('during',{})
        late=op.get('after',{})
        turn=op.get('next_actor')
        wire=read(d/f'{turn}.request.json') if turn is not None else {}
        side=None
        if sid is not None:
            src=read(d/f'{sid}.request.json')
            msg=read(d/f'{sid}.response.json')['choices'][0]['message']
            txt=msg.get('content')
            drafts=[dict(call_id=x['id'],tool=x['function']['name'],raw_arguments=x['function']['arguments'])
                    for x in msg.get('tool_calls') or []]
            assert src['tools'] or not drafts
            linked=[json.loads(m['content']).get('uncommitted',{}) for m in wire.get('messages',[])
                    if m['role']=='tool' and m.get('tool_call_id')==op['cid']]
            selected=op['side'].get('sample',early)
            def source(v):
                s=v.get('source')
                return s.get('evidence_id') if isinstance(s,dict) else s
            present=bool((txt or drafts) and any(v.get('text')==txt and v.get('draft_turn')==sid and
                         v.get('calls',[])==drafts and
                         source(v)==selected.get('source') for v in linked))
            if turn is not None and (txt or drafts):
                assert present
            side=dict(timing=op['side'],reply=txt,also_in_next_input=present)
            if src['tools']:
                side['candidates']=drafts
            if b['defer_visual']:
                assert not op['side']['submitted_in_motion']
        def patch(s):
            r=s.get('projected') or {}
            return dict(sim_s=s['sim_s'],sensor=s['source'],in_window=interval[0]<=s['sim_s']<interval[1],
                    rgb=[a[-1] for a in r.get('patches',[]) if a],chest=s['chest_sha256'])
        decision.append(dict(call=op['turn'],control=op['tool'],attempt=op['attempt'],
                 status=op['status'],instruction=op['args'],delta=op['actual_delta_base_mm'],
                 cumulative=op['from_start_mm'],early=early.get('sim_s'),end=late.get('sim_s'),
                 frames=[patch(s) for s in frame['samples']],side=side,next_actor=turn))
    samples=solve(d)
    ts=h['cost']['sim_s']
    observed={k:sum(s['pad_pairs']>0 for s in group if .45-1e-8<=s['t']<ts-1e-8)
              for k,group in samples.items()}
    result=dict(tag=tag,run=d.name,code=h['code'],condition=b['fixture'],mode=b['feedback'],
        deferred=b['defer_visual'],task=task,cost=h['cost'],material=events,stop=h['termination'],
        objects_contact_steps=observed,physical=h['physical']['periods'],motion=decision,
        history=[[r['turn'],r['role'],r.get('calls')] for r in h['history']],
        answers=[r['answer'] for r in h['history'] if 'answer' in r])
    return result


def compare(tags, *, delivery=False):
    entries=[row(t,delivery=delivery) for t in tags]
    assert len({e['task'] for e in entries})==len({e['code'] for e in entries})==1
    def image(e,f):
        file=Path('runs')/e['run']/'feedback'/f['sensor']/'d415.png'
        assert sha256(file.read_bytes()).hexdigest()==f['chest']
        return np.asarray(Image.open(file).convert('RGB')).astype(np.int16)
    assert entries[0]['condition']=='steady'
    for i,e in enumerate(entries):
        if not e['motion']:
            continue
        # Match the longest physically common prefix in earlier runs.
        def match(a):
            with np.load(Path('runs')/e['run']/'physics.npz') as p,np.load(
                        Path('runs')/a['run']/'physics.npz') as c:
                n=min(len(c['time']),len(p['time']))
                same=np.ones(n,dtype=bool)
                for k in c:
                    same&=np.all((c[k][:n]==p[k][:n]).reshape(n,-1),axis=1)
                return int(np.where(~same)[0][0]) if not same.all() else n
        a=max([k for k in entries[:i] if k['motion']] or [e],key=match)
        e['compared_to']=a['tag']
        first=e['motion'][0]
        ctrl=a['motion'][0]
        # Compare the sampled physical prefix, not hash equality of requests with different IDs.
        prefix=match(a)
        with np.load(Path('runs')/e['run']/'physics.npz') as p, np.load(
                   Path('runs')/a['run']/'physics.npz') as c:
            e['same_prefix_samples']=prefix
            end=min(float(c['time'][prefix-1]),float(p['time'][prefix-1])) if prefix else None
            e['same_prefix_until_s']=end
        ref={s['sim_s']:s for s in ctrl['frames']}
        for f in first['frames']:
            if end is None or f['sim_s']>end+1e-8 or f['sim_s'] not in ref:continue
            diff=abs(image(e,f)-image(a,ref[f['sim_s']])).max(axis=2)
            f.update(max_rgb_delta=int(diff.max()),changed_pixels=int((diff>0).sum()),
                     over_one_level=int((diff>1).sum()))
    return entries


if __name__=='__main__':
    import sys
    print(json.dumps(compare(sys.argv[1:]),ensure_ascii=False,allow_nan=False,indent=1))
