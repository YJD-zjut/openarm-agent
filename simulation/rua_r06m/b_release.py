"""B03 original effect vs captured geometry across the BPLACE1 handoff. No actor."""
from pathlib import Path
from hashlib import sha256
import base64
import json
import sys
import numpy as np
from .patch_replay import OUT, OpenArmFeed, Resident, segment_observation
from .cross_view import coverage
from .b_surface import project, tcp
from .goal_windows import trace

job = OUT.parent/'M05-R06BPLACE1'
assert (job/'exit').read_text().split()[-1]=='0'
root = job/'stage/simulation/runs'/(job/'run').read_text()
def read(name):
    return json.loads((root/(str(name)+'.json')).read_bytes())
def save(name, value):
    (OUT/(name+'.json')).write_text(json.dumps(value,indent=2,allow_nan=False))

assert trace(root)==json.loads((job/'trace.json').read_bytes())
first,second=read('operations')
assert first['actual_after']==second['actual_before']
stream=list(map(json.loads,(root/'stream.jsonl').read_bytes().splitlines()))
feed=OpenArmFeed(root,stream[0]['reference'],['d415','d435'],lambda *args,**kwargs:None)
feed.poll()
feed.finish_publications()
assert len(feed.log)==len(stream)==130
markers={}
for order,turn in enumerate((2,6,8)):
    msgs=read(f'{turn}.request')['messages']
    snap=json.loads(msgs[-2]['content'])
    key=snap['snapshot_id']
    body=read(key+'.body')['measurement']
    assert order==snap['operation_number'] and body['state_id']==key
    if order<2:
        op=(first,second)[order]
        assert op['observation_before']==key
        assert op['actual_before']['sim_time']==body['time_s']
    if order:
        op=(first,second)[order-1]
        assert op['actual_after']['sim_time']==body['time_s']
        m,=[m for m in msgs if m.get('tool_call_id') in (('fixture-3',) if order==1 else ('fixture-6',))]
        reply=json.loads(m['content'])
        for field in ('attempt_id','operation_number','intent','observation_before','status','partial','halted'):
            assert op[field]==reply[field]
        args=read(f'{4 if order==1 else 7}.request')['messages'][-2]['tool_calls'][0]['function']
        assert args['name']==op['tool'] and json.loads(args['arguments'])==op['intent']
    delivered={}
    for label,image in zip(msgs[-1]['content'][::2],msgs[-1]['content'][1::2],strict=True):
        camera=label['text']
        raw=base64.b64decode(image['image_url']['url'].split(',')[1],validate=True)
        assert raw==(root/(key+camera+'.png')).read_bytes()
        delivered[camera]=sha256(raw).hexdigest()
    assert set(delivered)=={'d415','d435'}
    markers[body['time_s']]=dict(order=order,snapshot=key,sha=delivered,turn=turn)

rows=[]
anchor=None
with Resident(OUT/'professional-service',OUT.name,'cpu',int(sys.argv[1])) as clip:
    for a,b in zip(stream[::2],stream[1::2],strict=True):
        assert a['state_id']==b['state_id'] and a['time_s']==b['time_s']
        assert a['camera']=='d415' and b['camera']=='d435'
        _,obs=feed._verified(a['revision'])
        _,wrist=feed._verified(b['revision'])
        row=dict(t=a['time_s'],revision=a['revision'],state=a['state_id'],
                 recorded_delta_ns=b['captured_ns']-a['captured_ns'],identity=None)
        if a['time_s'] in markers:
            row['goal_view']=markers[a['time_s']]
            regions=segment_observation(obs,'blue cube',predictor=clip.predict)
            mask=(regions.labels!=0)&obs.view.valid
            if not rows:
                points=obs.view.xyz[mask]
                assert len(points)
            row['fresh']=dict(query=regions.identity,request=regions.metadata['client_request_id'],
                count=regions.count,pixels=int(mask.sum()),
                surface_median_m=np.median(obs.view.xyz[mask],axis=0).tolist() if mask.any() else None,
                wrist=[coverage(regions,r['region_id'],wrist) for r in regions.page()['regions'] if r['valid_depth_pixels']])
        static=project(points,obs)
        contacts=obs.body['finger_contacts']
        both=contacts.get('left') is True and contacts.get('right') is True
        if not both:anchor=None
        if both and anchor is None and static['sufficient']:anchor=tcp(obs)
        rigid=None
        if anchor is not None:
            T=tcp(obs)@np.linalg.inv(anchor)
            rigid=project(points@T[:3,:3].T+T[:3,3],obs)
        choices=[x['signed']>0 for x in (static,rigid) if x and x['sufficient']]
        row.update(both=both,static=static,rigid=rigid,appearance=choices[0] if len(set(choices))==1 else None)
        rows.append(row)
save('observed',rows)
assert len([r for r in rows if 'fresh' in r])==3
# Only now inspect the physics evidence. Never infer object centre from surface.
w=read('window')
assert len(w['T0'])==2 and w['T0'][-1]==w['T1']
addr=read('layout')['block0']
with np.load(root/'physics.npz') as z:
    start,=np.flatnonzero(z['time']==rows[0]['t'])
    base=z['qpos'][start,addr:addr+3]
summary=[]
for v in w['T0']:
    q,=[r for r in rows if r['t']==v['t']]
    body=read(q['goal_view']['snapshot']+'.body')['measurement']
    assert v['qpos'][:addr]==body['joints']['position'] and not v['locked']
    summary.append(dict(t=v['t'],operation=v['operation'],contacts=v['contacts'],
        displacement_mm=((np.array(v['qpos'][addr:addr+3])-base)*1000).tolist(),
        revision=q['revision'],associations_unknown=q['identity'] is None))
save('effects',summary)
print(summary)
(OUT/'manifest.sha256').write_text(''.join(sha256(f.read_bytes()).hexdigest()+'  '+str(f.relative_to(root))+'\n'
                                          for f in sorted(root.rglob('*')) if f.is_file()))
