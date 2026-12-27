"""Read only, no model. Compare both read paths on each exact native publication.

Explicit on-demand already uses a verified decoder. The independent reference
below re-derives the selected score over all pixels in that cell from the
original per-trial audit where available. Known fields are used for scoring
after projection, never for generating the original control.
"""
from pathlib import Path
import json
from tempfile import TemporaryDirectory
import shutil
from types import SimpleNamespace
from time import monotonic_ns
import numpy as np

from rua_r07bm.changes import Timeline
from rua_r07bm.effects import read, sha
from rua_r06m.openarm_feed import OpenArmFeed
from rua_r07m.panda import one
from .late_check import OUT
from .focus import SpatialTimeline, location, _fixed_cell


class Playback:
    """One immutable reader on a prefix, no live clock check or action."""
    def __init__(self, root, ref, timeline):
        self.selection='change'
        self.index=timeline((root.name,ref),'d415')
        self.feed=OpenArmFeed(root,ref,('d415',),self._event)
        self.source={}
        self.trace=[]
        self.last=None

    def _event(self, kind, **data):
        if kind=='queued':
            src=data['source']
            obs=self.feed.observation(src,'d415')
            self.last=self.index.add(src,obs)
            self.source[self.last.camera_revision]=src

    def _obs(self,row):
        return self.feed.observation(self.source[row.camera_revision],'d415')

    def _write(self, name, **data):
        assert name=='location'
        self.trace.append(data)

    def measure(self, p):
        start=monotonic_ns()
        self.feed.poll()
        self.feed.finish_publications()
        prepared=monotonic_ns()
        result, info=location(self,p)
        ranked=monotonic_ns()
        assert result is not None
        self._obs(result)
        r=self.trace[-1]
        return dict(attach_ms=(prepared-start)*1.e-6, rank_ms=(ranked-prepared)*1.e-6, **r,
            selected_sha=result.camera_evidence, selected_state=result.state_id)


def same(tag, root, tmp, inverted):
    job=OUT.parent/('M05-R07'+tag)
    src=root/(job/'run').read_text().strip()
    event=read(src/'events.json')
    calls={x['i']:x['result'] for x in event['calls']}
    first=one(s for s in calls[2]['surfaces']['d415'] if np.argmax(s['rgb'])==1)
    answer=calls[6]
    n=answer['through_revision']
    raw=(src/'stream.jsonl').read_bytes().splitlines(keepends=True)[:n]
    records=list(map(json.loads,raw))
    assert len(records)==n and [x['revision'] for x in records]==list(range(1,n+1))
    path=tmp/src.name
    path.mkdir()
    (path/'stream.jsonl').write_bytes(b''.join(raw))
    (path/'stream').symlink_to((src/'stream').resolve(),target_is_directory=True)
    ref=answer['reference']
    x,y=map(round,first['uv'])
    focus=dict(revision=1,x=x,y=y)
    original=answer.get('projection')
    if original:
        assert focus==original['focus']
    order=(SpatialTimeline,Timeline) if inverted else (Timeline,SpatialTimeline)
    records={}
    for typ in order:
        r=Playback(path,ref,typ)
        measured=r.measure(focus)
        records[typ.__name__]=measured
    a,b=(records[k] for k in ('Timeline','SpatialTimeline'))
    for k in ('scores','selected','selected_sha','selected_state'):
        assert a[k]==b[k],(k,tag)
    if original:
        # Unrounded equality, not equality within Y2 pixel deltas.
        assert a['selected_sha']==answer['evidence'] and a['selected']==answer['selected_revision']
        assert a['info']['change']==original['change']
    # Counter-query: deliberately choose the initial blue surface in the
    # verifier only. No change to the caller's historical action or grades.
    other=one(s for s in calls[2]['surfaces']['d415'] if np.argmax(s['rgb'])==2)
    u,v=map(round,other['uv'])
    if not isinstance(r.index,SpatialTimeline):
        r=Playback(path,ref,SpatialTimeline)
        r.measure(focus)
    alternate,explain=location(r,dict(revision=1,x=u,y=v))
    for bad in (dict(focus,revision=2),dict(focus,x=-1),dict(focus,y=True),dict(focus,x=640)):
        assert location(r,bad)[0] is None
    print(tag,'matched',a['selected'],'other',alternate and alternate.camera_revision,
          'global',answer['peak_revision'],'rank ms',round(a['rank_ms'],3),round(b['rank_ms'],3),flush=True)
    return dict(ordered=list(records),run=src.name, native_steps=n,stream_sha256=sha(b''.join(raw)),
                result=records,other=alternate and alternate.camera_revision,other_measure=explain,
                original_global_peak=answer['peak_revision'],original=answer['selected_revision'])


def controls(report,path):
    src=Path('runs')/report['run']
    logs=(src/'stream.jsonl').read_bytes().splitlines(keepends=True)
    selected=report['result']['Timeline']['selected']
    sub=path/'controls'/src.name
    (sub/'stream').mkdir(parents=True)
    lines_to_keep=[logs[0],logs[selected-1],logs[34]]
    for l in lines_to_keep:
        file=json.loads(l)['file']
        shutil.copyfile(src/'stream'/file,sub/'stream'/file)
    ref=json.loads(logs[0])['reference']
    focus=report['result']['Timeline']['info']['focus']
    (sub/'stream.jsonl').write_bytes(logs[0])
    r=Playback(sub,ref,SpatialTimeline)
    r.feed.poll()
    assert location(r,focus)[0] is None
    (sub/'stream.jsonl').write_bytes(b''.join(lines_to_keep))
    r.feed.poll()
    row,info=location(r,focus)
    assert row.camera_revision==selected and r.index.summary()['missing_revision_ranges']==[(2,selected-1),(selected+1,34)]
    src1=r._obs(row)
    shifted=np.array(src1.view.source['T_base_camera'])
    shifted[0,3]+=.02
    moved=SimpleNamespace(view=SimpleNamespace(valid=src1.view.valid,source=dict(T_base_camera=shifted)),K=src1.K)
    assert _fixed_cell(r.index.initial,moved,None) is None
    # Tamper one copied packet only. Revalidate via the real feed before any professional use.
    (sub/'stream'/json.loads(lines_to_keep[1])['file']).write_bytes(b'changed')
    try:r._obs(row)
    except ValueError as exc:assert 'archive_integrity' in str(exc)
    else:raise AssertionError('tampered record accepted')
    return dict(one_record='unknown',gaps=r.index.gaps,motion='not comparable',
                altered='rejected',scope='developer selections; no professional calls, outcomes or writes')


def main():
    records={}
    with TemporaryDirectory() as base:
        for i,tag in enumerate(('CL1R','CL2','CL3','CL4','CL5','CL6','CL7','CL8','CL9','BL6')):
            root=Path('runs') if tag.startswith('C') else Path.home()/'evorua-r07-monitor/simulation/runs'
            records[tag]=same(tag,root,Path(base),i%2==1)
            (OUT/(tag+'.json')).write_text(json.dumps(records[tag],indent=2,allow_nan=False))
        (OUT/'controls.json').write_text(json.dumps(controls(records['CL2'],Path(base)),indent=2))


if __name__=='__main__':
    main()
