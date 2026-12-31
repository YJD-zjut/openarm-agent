"""Live interface exercised on B originals; no clock, control or model in this replay."""
from base64 import b64decode
from contextlib import chdir
from io import BytesIO
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch, PropertyMock
import numpy as np
from PIL import Image
from rua_r07m.panda import read_subset, sha
from rua_r07bm.cross import B, OUT, ROOT
from rua_r07bm.joint import stage
from .gallery import HistoryGallery, CAMERAS


def check(tag, work, Session, Parent):
    run, data, manifest = read_subset(B/tag)
    rec = json.loads((OUT.parent/'I01-R07BX1'/(tag+'.json')).read_bytes())
    assert manifest == rec['archive'] and run == rec['run']
    turn = rec['handoff']['next_request']
    cutoff = rec['requests'][str(turn)]['preflight_ns']
    ids = sorted(int(k) for k,v in rec['frames'].items() if v['publish_ns'] <= cutoff)
    folder = work/run
    folder.mkdir()
    clock = [json.loads(x) for x in data[run+'/clock.jsonl'].splitlines()]
    assert [v['step'] for v in clock if v['kind']=='publish' and v['ns']<=cutoff] == ids
    for step in ids:
        name = f'r05-frame-{step}.npz'
        raw = data[run+'/'+name]
        assert rec['frames'][str(step)]['evidence'] == 'sha256:'+sha(raw)
        (folder/name).write_bytes(raw)
    class Candidate(HistoryGallery, Session):
        pass
    s = object.__new__(Candidate)
    s.arm = SimpleNamespace(run=folder)
    s.source, s.seen, s.snapshot = 'developer', set(), None
    s.readonly = s.unknown = True
    s.diagnostic = dict(physical_stop='not established')
    s.active_task_event='consumer'
    events=[]
    def emit(self,kind,**data):
        events.append(dict(kind=kind,**data))
    with patch.object(Parent,'event',emit), patch.object(Parent,'model_tools',new_callable=PropertyMock,
                                                         return_value=[]):
        assert s.model_tools[-1]['function']['name']=='sensor_history'
        directory = s.actor('dir','sensor_history',{})
        assert directory['steps']==ids
        no = s.actor('unpublished','sensor_history',dict(step=ids[-1]+1))
        assert no['status']=='not_started'
        s.actor('existing','sensor_history',dict(step=ids[-1]))
        raw_images=s.extra
        assert [sha(np.asarray(Image.open(BytesIO(b64decode(c['image_url']['url'].split(',')[1])))).tobytes())
                for c in raw_images['content'][1:]] == rec['frames'][str(ids[-1])]['image_sha256']
        summary=[]
        for cam in CAMERAS:
            s.extra=None
            r = s.actor(cam,'sensor_history',dict(overview=cam))
            assert not r['executed'] and not r['action_snapshot'] and not r['execution_authorization']
            assert r['steps']==ids and s.snapshot is None and s.readonly and s.unknown
            assert len(s.extra['content'])==2 and not s.camera_pair(s.extra)
            png = b64decode(s.extra['content'][1]['image_url']['url'].split(',')[1],validate=True)
            (OUT/(tag+'-'+cam+'.png')).write_bytes(png)
            assert sha(png)==r['image_sha256']
            photo=Image.open(BytesIO(png))
            w,h=r['tile_wh']
            journal=events[-2]
            assert journal['kind']=='gallery_prepared' and journal['consumer']=='consumer'
            for j,src in enumerate(journal['sources']):
                info=rec['frames'][str(ids[j])]
                assert src['producer'] is None and src['key']==ids[j] and src['evidence']==info['evidence']
                assert info['capture_field_ns']==src['capture_ns']<=info['publish_ns']<=cutoff
                x,y=(j%r['columns'])*w,(j//r['columns'])*h
                tile=photo.crop((x,y,x+w,y+h))
                with np.load(BytesIO(data[run+f'/r05-frame-{ids[j]}.npz']),allow_pickle=False) as z:
                    expected=Image.fromarray(z[cam]).resize((w,h),Image.Resampling.BOX)
                    assert expected.tobytes()==tile.tobytes()
                assert sha(tile.tobytes())==src['tile_sha256']
            summary.append(journal)
        # Only one historical image actually requested, despite same-file directory.
        last=s.actor('one','sensor_history',dict(overview=CAMERAS[0],from_step=ids[-1]))
        assert last['steps']==ids[-1:] and last['tile_wh']==[384,384]
        assert events[-2]['sources'][0]['tile_sha256']==rec['frames'][str(ids[-1])]['image_sha256'][0]
        # Positive and negative attribution using synthesized reader events on the copy.
        probe = events[-2]['sources'][0]
        stamp=probe['capture_ns']
        stage=dict(step=ids[-1],capture_ns=stamp,evidence=probe['evidence'])
        for j,task in enumerate(['previous','other']):
            s.event('latest_window',started_ns=stamp-2,returned_ns=stamp+1,call_id='window'+str(j),
                    task=task,stages=[stage])
            s.actor('old'+str(j),'sensor_history',dict(overview=CAMERAS[0],from_step=ids[-1]))
            assert events[-2]['sources'][0]['producer']==(None if j else dict(task=task,call_id='window0'))
        for j,args in enumerate([dict(overview='x'),dict(overview=CAMERAS[0],step=ids[-1]),
                dict(overview=CAMERAS[0],through_step=True),
                dict(overview=CAMERAS[0],from_step=ids[-1]+1),
                dict(overview=CAMERAS[0],from_step=20,through_step=10)]):
            s.extra=None
            bad=s.actor('bad'+str(j),'sensor_history',args)
            assert bad['status']=='not_started' and not bad['dispatched'] and not s.extra
        try:s.actor('dir','sensor_history',dict(overview=CAMERAS[0]))
        except ValueError:pass
        else:raise AssertionError('duplicate accepted')
        # Missing and mislabeled bytes on independent temporary copies only.
        f=folder/f'r05-frame-{ids[1]}.npz'
        f.unlink()
        assert s.actor('gap','sensor_history',dict(overview=CAMERAS[0]))['steps']==ids[:1]+ids[2:]
        f.write_bytes((folder/f'r05-frame-{ids[0]}.npz').read_bytes())
        s.extra=None
        assert s.actor('wrong','sensor_history',dict(overview=CAMERAS[0]))['status']=='not_started'
        assert s.extra is None
    print(tag,run,ids,len(rec['requests'][str(turn)]['motion_images']),flush=True)
    return dict(run=run,archive=manifest,turn=turn,cutoff=cutoff,steps=ids,
                original_motion_images=rec['requests'][str(turn)]['motion_images'],
                explicit_developer_reads=summary,agent_delivery=None)


def main():
    with TemporaryDirectory() as tmp:
        report = stage(Path(tmp))
        with chdir(ROOT/'R01/a0'):
            from rua_r05.sensors import SensorSession
            from rua_r05.workspace import Session
            rows = {t:check(t,Path(tmp),SensorSession,Session)
                    for t in ('R07S101','R07S102','R07S103','R07S104')}
        report.update(rows=rows,producer_test='synthetic windows only',models=0,physical_steps=0)
        (OUT/'replay.json').write_text(json.dumps(report,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
