"""Replay just the passive read path over the release archive. No writer."""
from base64 import b64decode
from contextlib import chdir
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from threading import Event
from unittest.mock import patch
import json
import unittest

from rua_r07bm.joint import git,stage
from .panda_region import ROOT,subset,one,save,sha,rows
from .gallery import HistoryGallery
from .provenance import coalesced,SensorProvenance
from .check_coverage import accepted_size


def compare(run,ev,raw,work,overlay,tag):
    from rua_r06 import latest
    from rua_r05.sensors import SensorSession
    from . import gallery

    class ReadOnly(SensorSession):
        def event(self,kind,**kw):
            self.records.append(dict(kind=kind,**kw))
        def current(self):
            return {'steps':self.step}
        def actor(self,cid,name,args):
            # Exactly one historical callback. There is no arm or controller.
            assert name=='move' and not args and cid==self.expected['call_id']
            self.step=self.expected['end']
            self.sink.append(cid)
            return self.answer

    class Old(HistoryGallery,latest.Latest,ReadOnly):
        pass

    class New(SensorProvenance,Old):
        pass

    class RecordedWindow(Event):
        def __init__(self):
            super().__init__()
            self.started_ns=window['started_ns']
        def finish(self):
            self.returned_ns=window['returned_ns']
            self.set()

    root=work/('new' if overlay else 'old')/run
    root.mkdir(parents=True)
    session=object.__new__(New if overlay else Old)
    session.seen=set()
    session.log=SimpleNamespace(inflight=False)
    session.arm=SimpleNamespace(run=root)
    session.review_mode='latest-serial'
    session.diagnostic=session.unknown=session.readonly=False
    session.sink=[]
    session.records=[]
    session.source='self'
    owner={}
    sensor=one(ev['gallery_prepared'])
    calls=[]
    active=[w for w in ev['latest_window'] if w.get('execution') and w.get('end') is not None]
    for window in active:
        session.active_task_event=window['task']
        session.step=window['start']
        session.extra=None
        session.expected=window
        session.answer=one(e['result'] for e in ev['receipt'] if e.get('call_id')==window['call_id'])
        original=deepcopy(session.answer)
        for n in window['seen']:
            assert n not in owner
            owner[n]=dict(task=window['task'],call_id=window['call_id'])
            f=f'r05-frame-{n}.npz'
            (root/f).write_bytes(raw[f])
        with patch.object(latest,'MotionWindow',RecordedWindow),patch(
                'r04_event.time.monotonic_ns',return_value=window['returned_ns']+1):
            result=session.actor(window['call_id'],'move',{})
        assert session.answer==original and result is session.answer
        logged=session.records[-1]
        assert logged['kind']=='latest_window' and ('capture_records' in logged)==overlay
        assert logged['seen']==window['seen'] and logged['projected']==window['projected']
        assert [x['step'] for x in logged['stages']]==[x['step'] for x in window['stages']]
        assert session.extra and len(session.extra['content'])==3
        calls.append(dict(call=window['call_id'],seen=window['seen'],control_result='unaltered',
             auto=window['stages'][-1]['step'],extra=[r['step'] for r in coalesced(logged,run)]))
    assert len(session.sink)==len(active)
    session.active_task_event='different-consumer'
    session.unknown=session.readonly=True
    session.extra=None
    with patch.object(gallery,'monotonic_ns',return_value=sensor['ready_ns']):
        args=dict(from_step=min(owner),through_step=max(owner))
        response=session.actor('query','sensor_history',args)
    req,prepared,receipt=session.records[-3:]
    assert req['args']==dict(overview='agentview',**args)
    assert req.get('requested_args')==(args if overlay else None)
    assert prepared['grid']==sensor['grid'] and prepared['consumer']==session.active_task_event
    pic=b64decode(session.extra['content'][1]['image_url']['url'].split(',')[1],validate=True)
    assert sha(pic)==response['image_sha256'] and accepted_size(pic)
    assert not response['executed'] and not response['action_snapshot'] and response['execution_authorization'] is None
    assert session.unknown and session.readonly and len(session.sink)==len(active)
    if not overlay:
        assert prepared['sources']==sensor['sources']
    else:
        assert all(v['producer']==owner[v['key']] for v in prepared['sources'])
        one_win=next(e for e in session.records if e.get('capture_records') and len(e['capture_records'])>1)
        first=one_win['capture_records'][0]
        assert first['step']!=one_win['stages'][0]['step']
        for bad in [dict(start=first['step']),dict(started_ns=first['capture_ns']+1),
                    dict(returned_ns=first['capture_ns']),dict(seen=[]),dict(execution=None),
                    dict(capture_records=[dict(first,run='elsewhere')]),dict(capture_records=[]),
                    dict(capture_records=[first,first]),dict(capture_records=[dict(first,received_ns=1)])]:
            assert first not in coalesced(dict(one_win,**bad),run)
        key=run,first['step'],first['evidence'],first['capture_ns']
        assert session._gallery_origins[key]==owner[first['step']]
        assert session._gallery_origins.get((*key[:2],'sha256:changed',key[-1])) is None
        session.event(**dict(one_win,task='conflict'))
        assert session._gallery_origins[key] is None
    return dict(tag=tag,overlay=overlay,prepared=prepared,calls=calls,request=req,reply=response,
           attributed=sum(s['producer'] is not None for s in prepared['sources']))


def main():
    run,raw,manifest,reg,ev,_=subset('R07S210','de06d4ae')
    assert reg['review_mode']=='latest-serial'
    with TemporaryDirectory() as d,chdir(ROOT/'R01/a0'):
        work=Path(d)
        versions=stage(work)
        a,b=[compare(run,ev,raw,work,flag,'R07S210') for flag in (False,True)]
        assert a['reply']==b['reply'] and len(a['calls'])==len(b['calls'])
        assert a['attributed']==6 and b['attributed']==17
        versions['original_latest']=git('rev-parse','481c31e5:simulation/rua_r06/latest.py').decode().strip()
        versions['archive']=manifest
        print('serial record projection',a['attributed'],'->',b['attributed'],'unchanged PNG',a['reply']['image_sha256'],flush=True)
        save('attribution.json',dict(versions=versions,original=a,candidate=b,
            scope='Post-exit read path with recorded call windows and mocked consumer. Not original ownership or delivery.'))
        suite=unittest.defaultTestLoader.loadTestsFromNames(['rua_r06.test_latest','rua_r06.test_note_batch'])
        r=unittest.TextTestRunner(verbosity=2).run(suite)
        assert r.wasSuccessful() and not r.skipped


if __name__=='__main__':
    main()
