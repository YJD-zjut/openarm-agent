"""Replay a pinned two-camera OpenArm source. Never run a control or model."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

from rua_r06 import test_stream
from .openarm_feed import OpenArmFeed


def verify(run, out):
    data = (run/'stream.jsonl').read_bytes()
    events = list(map(json.loads, data.splitlines()))
    reference, = {e['reference'] for e in events}
    stamps = []
    views = ('d415','d435')
    def emit(kind,**fields):
        stamps.append(dict(kind=kind,**fields))
    def feed(*, root=run, cameras=views):
        return OpenArmFeed(root,reference,cameras,emit)
    f = feed()
    f.poll()
    f.poll()
    f.finish_publications()
    auto = [r['source'] for r in stamps if r['kind']=='queued']
    assert len(auto)*2 == len(events) and len(auto) > 1
    assert sum(r['kind']=='replaced' for r in stamps) == len(auto)-1
    digests = []
    for i,p in enumerate(auto):
        assert list(p['views']) == list(views) and not p['absent']
        assert p['mode']=='playback' and p['step']==2*i+2
        assert p['capture_ns'] < p['last_capture_ns']
        assert p['state']['state_id'] == events[2*i]['state_id'] == events[2*i+1]['state_id']
        for camera in views:
            obs = f.observation(p, camera)
            e = events[p['views'][camera]['revision']-1]
            with np.load(run/'stream'/e['file'],allow_pickle=False) as raw:
                assert np.array_equal(raw['rgb'],obs.rgb)
                assert np.array_equal(raw['z'],obs.view.depth,equal_nan=True)
                assert np.array_equal(raw['K'],obs.K)
                assert np.array_equal(raw['T'],obs.view.source['T_base_camera'])
                assert p['state']==json.loads(str(raw['body']))
            digests.append(hashlib.sha256(obs.rgb.tobytes()).hexdigest())
    with (out/'replay.jsonl').open('x') as stream:
        for stamp in stamps:
            print(json.dumps(stamp,allow_nan=False),file=stream)

    checks=[]
    def check(name,condition):
        if not condition:
            raise AssertionError(name)
        checks.append(name)
    def rejects(name,fn,*args):
        try:
            fn(*args)
        except ValueError:
            checks.append(name)
        else:
            raise AssertionError(name)
    box=f.box
    active=box.take()
    check('latest full auto despite backlog',active['source']==auto[-1])
    check('manual scheduled while active',f.request(1,'older')=='queued')
    check('active cannot be displaced',box.take() is None)
    box.finish(active['seq'],'protocol only')
    manual=box.take()
    assert manual['request']=='older'
    check('old manual kept after end',list(manual['source']['views'])==['d415'])
    check('old manual exact bytes',hashlib.sha256(f.observation(
        manual['source'],'d415').rgb.tobytes()).hexdigest()==digests[0])
    box.finish(manual['seq'],'read')
    check('no duplicate after poll',box.take() is None)
    rejects('unknown revision',f.request,0,'read')
    rejects('closed ingestion',f.add,events[0])
    for field,value in [('state',{}),('sim_s',-2),('evidence','bad'),('frame','other')]:
        rejects('changed selected '+field,f.observation,dict(auto[0],**{field:value}),'d435')

    g=feed()
    first, second, third, fourth=events[:4]
    g.add(first)
    check('partial available explicitly',g.request(1,'now')=='queued')
    item=g.box.take()
    check('first exposure not paired by time',item['source']['absent']==['d435'])
    g.box.finish(item['seq'],'read')
    rejects('duplicate',g.add,first)
    for field,value in [('run','foreign'),('frame','world'),('body_id','other'),
                        ('source','replay'),('reference','another'),('camera','d415'),
                        ('evidence','sha256:0'),('calibration_sha256','other'),
                        ('state_id',first['state_id']+'1'),('time_s',999),
                        ('snapshot_id',third['snapshot_id']),('captured_ns',1),
                        ('received_ns',0),('published_ns',1),('quat_xyzw',[]),
                        ('tcp_m',[]),('slides_m',[]),('contacts',{})]:
        rejects('bad '+field,g.add,dict(second,**{field:value}))
    g.add(second)
    check('invalid rows did not advance',g.box.take()['source']['step']==2)
    h=feed()
    h.add(first)
    h.add(third)
    rejects('late camera',h.add,second)
    check('missed explicitly',h.box.auto['source']['absent']==['d435'])
    rejects('unobserved old revision',h.request,2,'lookup')
    h.add(fourth)
    check('new complete after missing',h.box.take()['source']['step']==4)
    check('missing revision disclosed',any(x['kind']=='gap' and x['first']==x['last']==2 for x in stamps))
    single=feed(cameras=('d415',))
    single.add(first)
    check('single legal view',single.box.take()['source']['absent']==[])
    only=feed()
    only.add(second)
    only.finish_publications()
    check('tail partial disclosed',only.box.take()['source']['absent']==['d415'])
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)/run.name
        root.mkdir()
        (root/'stream').symlink_to((run/'stream').resolve())
        p=root/'stream.jsonl'
        row1,row2=data.splitlines(keepends=True)[:2]
        p.write_bytes(row1+row2[:-1])
        k=feed(root=root)
        k.poll()
        check('incomplete line deferred',k.log.last==1)
        with p.open('ab') as log:log.write(b'\n')
        k.poll()
        check('new complete line read once',k.log.last==2 and k.box.seq==1)
    suite=unittest.defaultTestLoader.loadTestsFromModule(test_stream)
    result=unittest.TextTestRunner().run(suite)
    assert result.wasSuccessful() and result.testsRun
    return dict(run=run.name,reference=reference,
                stream_sha256=hashlib.sha256(data).hexdigest(),native=len(events),
                packets=len(auto),rgb_sha256=digests,coalesced=len(auto)-1,
                common_tests=result.testsRun,tests=checks,mode='playback; no model input')


if __name__=='__main__':
    out=Path(os.environ['R04_OUTPUT'])
    report=verify(Path(sys.argv[1]),out)
    (out/'result.json').write_text(json.dumps(report,indent=2))
    print(report['native'],report['packets'],len(report['tests']),report['common_tests'])
