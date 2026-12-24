"""Replay original A17 observations through the actual study request and review path.
Archived inputs and controlled transport errors only. No live model or physical step.
"""
import io,contextlib,tarfile,sys,json,base64,copy,tempfile,hashlib
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import numpy as np
from PIL import Image
from rua_r05m.simple_framework import SimpleRelocate
from rua_r05.snapshot_context import project
from rua_perception.state import SelfWorld
from study import run
from plan import mj

src=Path(sys.argv[1])
assert hashlib.sha256(src.read_bytes()).hexdigest()=='3cb32fe40f13057a5b67e9d84ef0f0c133656143d81dd935b6136641d76fc977'
with tarfile.open(src) as t:
    a={Path(m.name).name:t.extractfile(m).read() for m in t if m.isfile()}
read=lambda k:json.loads(a[k+'.json'])
req=lambda i:read(str(i)+'.request')
hist=req(42)['messages']
digest=lambda m:hashlib.sha256(json.dumps(m,ensure_ascii=False).encode()).hexdigest()
rows=[json.loads(m['content']) for m in hist if m['role']=='tool' and 'snapshot_id' in json.loads(m['content']) and 'clock' in json.loads(m['content'])]
ids=[r['snapshot_id'] for r in rows]
assert len(set(ids[-27:]))==27
def rgb(sid,c):return np.asarray(Image.open(io.BytesIO(a[sid+c+'.png'])))
cams=['d415','d435']
assert len(set(r['clock']['sample_s'] for r in rows[-27:]))==1
assert len(set(r['operation_number'] for r in rows[-27:]))==1
print('clock/op',rows[-1]['clock']['sample_s'],rows[-1]['operation_number'])
for cam in cams:
    vals=[np.abs(rgb(i,cam).astype(int)-rgb(ids[-27],cam)) for i in ids[-26:]]
    print(cam,'vs first (pixels,peak)',max(int((v!=0).any(axis=2).sum()) for v in vals),max(int(v.max()) for v in vals))
for i in [1,9]:
    ms=req(i)['messages']
    assert project(ms)==ms and ms[-1]['role']=='user'
    print('cross-action',i,json.loads(ms[-2]['content'])['clock']['sample_s'],digest(ms[-1]))
assert req(1)['messages'][-1]!=req(9)['messages'][-1]
triple=hist[-9:]
assert len(project(triple))==6
for key,value in [('error','failed'),('operation_number',50),('execution_unknown',True),('surfaces',{}),('clock',None)]:
    alt=copy.deepcopy(triple)
    d=json.loads(alt[4]['content']);d[key]=value;alt[4]['content']=json.dumps(d)
    assert project(alt)==alt
alt=copy.deepcopy(triple);alt[3]['content']='复查理由不同'
assert project(alt)==alt
alt=copy.deepcopy(triple);alt[-1]['content'][1]['image_url']['url']='bad'
assert project(alt)==alt
# Synthetic boundary and image perturbations use archived real camera inputs.
fresh=req(9)['messages'][-3:]
assert project(hist+fresh)==project(hist)+fresh
late=copy.deepcopy(fresh)
clocked=json.loads(late[1]['content'])
clocked['clock'].update(previous_query=[ids[-1],rows[-1]['clock']['sample_s']],sample_s=10.,delta_s=10.-rows[-1]['clock']['sample_s'])
clocked['body_measurement']['sim_time']=10.
late[1]['content']=json.dumps(clocked)
assert project(hist+late)==project(hist)+late
alternate=copy.deepcopy(triple)
alternate[-1]=copy.deepcopy(req(1)['messages'][-1])
assert project(alternate)[-1]==alternate[-1]
repeated=copy.deepcopy(triple)
repeated[-3]['tool_calls'][0]['id']=repeated[-2]['tool_call_id']=triple[0]['tool_calls'][0]['id']
assert project(repeated)==repeated
assert len({a[i+'d415.png'] for i in ids[-27:]})==27
print('27 distinct d415 PNGs, latest exact even on same-clock image swap')
print('broken chains, malformed, distinct intent, cross-clock OK')
def forbid(*a,**k):raise AssertionError('external effect')
with tempfile.TemporaryDirectory() as tmp,patch.object(mj,'mj_step',forbid),patch('socket.socket.connect',forbid):
    s=NS(memory=SelfWorld(),cameras_by_id={},snap=ids[-1],locked=False,run=Path(tmp),d=NS(time=rows[-1]['clock']['sample_s']),close=lambda:None)
    p=SimpleRelocate(semantic_port=19999)
    cfg,tools,task,budget=p.setup()
    for sid in ids:
        body=read(sid+'.body')['measurement']
        s.memory.record_body(body)
        for cam in cams:
            obs=NS(identity=NS(snapshot_id=sid,state_id=sid,camera=cam,frame=body['frame'],time_s=body['time_s'],source='archived A17'),rgb=rgb(sid,cam))
            s.memory.attach(obs)
            s.cameras_by_id[sid,cam]=obs
    for sid in ids[-27:]:
        for cam in cams:
            args=dict(snapshot_id=sid,camera=cam)
            result=p.call(s,'review_snapshot',args,{})
            images=p.images_for(s,'review_snapshot',args,result)
            assert not any(result[k] for k in ['executed','action_snapshot','new_observation'])
            assert result['historical']==(sid!=s.snap)
            raw=base64.b64decode(images[1]['image_url']['url'].split(',')[1])
            assert np.array_equal(np.asarray(Image.open(io.BytesIO(raw))),rgb(sid,cam))
    from rua_r04b.review import SnapshotArchive
    assert SnapshotArchive.call(p,s,'review_snapshot',dict(snapshot_id='absent',camera='d435'),{})['error']=='unknown_or_inconsistent_snapshot'
    assert s.snap==ids[-1]
    print('review 54/54, absent refused, current unchanged')
    class Replay(SimpleRelocate):
        sim_class=staticmethod(lambda cfg:s)
        def setup(self):return dict(window04=False),tools,task,budget
        def started(self,sim):self.ids=set()
        def begin(self,sim,hist0,events):return copy.deepcopy(hist)
        def tools_for(self,sim,api):return req(42)['tools']
    for enabled in [False,True]:
        policy=Replay(semantic_port=19999);policy.snapshot_context=enabled
        for end in ['service_exception','delivery_unknown','review_snapshot','review_unavailable']:
            policy.tools_for=lambda sim,api:[t for t in req(42)['tools'] if end!='review_unavailable' or t['function']['name']!='review_snapshot']
            seen=[]
            def invoke(d):
                seen.append(copy.deepcopy(d))
                if end=='delivery_unknown':raise ConnectionError()
                if end=='review_snapshot' and len(seen)==1:
                    r=read('41.response')
                    r['choices'][0]['message']['tool_calls'][0]['function']=dict(name=end,arguments=json.dumps(dict(snapshot_id=ids[-11],camera='d415')))
                    return r
                return read('42.response')
            with contextlib.redirect_stdout(io.StringIO()):run('B02',model=invoke,experiment=policy,effort='low',limit=None)
            events=json.loads((s.run/'events.json').read_bytes())
            assert events['termination']==('delivery_unknown' if end=='delivery_unknown' else 'service_exception'),events['termination']
            assert seen[0]['messages']==(project(hist) if enabled and end!='review_unavailable' else hist)
            assert json.loads((s.run/'history.json').read_bytes())[:len(hist)]==hist
            if end=='review_snapshot':
                assert len(seen)==2 and seen[1]['messages'][:-3]==seen[0]['messages']
                assert ids[-11] in seen[1]['messages'][-1]['content'][0]['text']
            print(enabled,end,len(seen),events['termination'])

# Exercise the complete loop, including study.run's own reading/encoding of
# both archived PNGs per receipt. No hard-coded action is sent to a robot.
with tempfile.TemporaryDirectory() as tmp,patch.object(mj,'mj_step',forbid),patch('socket.socket.connect',forbid):
    s.run=Path(tmp)
    expected=json.loads(Path(__file__).with_name('replay.json').read_text())
    class Chain(Replay):
        def begin(self,sim,hist0,events):return req(15)['messages']
        def call(self,sim,name,args,events):
            assert name=='get_robot_snapshot' and args=={}
            result=rows[-27+len(events['calls'])]
            sim.snap=result['snapshot_id']
            for cam in cams:
                f=sim.snap+cam+'.png'
                (sim.run/f).write_bytes(a[f])
            return result
    for enabled in [False,True]:
        policy=Chain(semantic_port=19999)
        policy.snapshot_context=enabled
        calls=[]
        def transport(d):
            i=15+len(calls)
            assert digest(d)==expected[i]['projected' if enabled else 'raw'],i
            calls.append(i)
            return read(str(i)+'.response')
        with contextlib.redirect_stdout(io.StringIO()):run('chain',model=transport,experiment=policy,effort='low',limit=None)
        ev=json.loads((s.run/'events.json').read_bytes())
        assert calls==list(range(15,43)),(calls,ev.get('exception'))
        assert len(ev['calls'])==27 and ev['termination']=='service_exception'
        assert json.loads((s.run/'history.json').read_bytes())==hist
        print('archived tool chain',enabled,len(calls),'requests',len(ev['calls']),'snapshots; complete history and wire hashes match')
