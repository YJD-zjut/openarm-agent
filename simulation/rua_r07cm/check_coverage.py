"""Development re-projection of real packets. No HTTP, policy or command.

Mirror one real tool callback and the existing mandatory image shape check.
Do not confuse reaching the template invocation with accepted delivery.
"""
from base64 import b64encode
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image

from harness01 import context
from rua_r07m.panda import one, sha
from rua_r07bm.cross import OUT, save
from .panda_region import subset
from .coverage import WindowCoverage
from .gallery import frames, HistoryGallery


class StopAtTemplate(RuntimeError):
    pass


def accepted_size(png):
    wire=dict(model='qwen4',messages=[dict(role='user',content=[
        dict(type='image_url',image_url=dict(url='data:image/png;base64,'+b64encode(png).decode()))])])
    with patch.object(context,'post',side_effect=StopAtTemplate()) as post:
        try:
            context.count(wire)
        except ValueError as exc:
            assert str(exc)=='unsupported image size' and not post.called
            return False
        except StopAtTemplate:
            assert post.call_args.args[0]=='/apply-template'
            return True
    raise AssertionError('HTTP must be unreachable')


class Callback:
    def event(self, *a, **kw):
        return 'same event'

    def actor(self, cid, name, args):
        if self.window:
            assert self.event('latest_window',**self.window)=='same event'
        self.extra=self.picture
        return self.receipt


class Projection(WindowCoverage,HistoryGallery,Callback):
    pass


def calls(run, ev):
    obj=Projection()
    obj.arm=SimpleNamespace(run=Path(run))
    obj.active_task_event=one(ev['current_user_task'])['id']
    obj.unknown=False
    summary=[]
    for w in ev['latest_window']:
        cid=w['call_id']
        receipt=one(e['result'] for e in ev['receipt'] if e.get('call_id')==cid)
        obj.window=w
        obj.picture=bool(w['projected'])
        obj.receipt=receipt
        base=deepcopy(receipt)
        original=deepcopy(w)
        reply=obj.actor(cid,'move',{})
        assert base==receipt and original==w
        if not w['projected']:
            assert reply==base
            continue
        item=reply.pop('motion_images')
        assert reply==receipt and item['recorded_steps']==w['seen']
        assert item['automatic_projection_step']==w['seen'][-1]
        summary.append(dict(cid=cid,start=w['start'],end=w['end'],info=item))
        for bad in (dict(task='different'),dict(execution=None),dict(call_id='different'),
                    dict(seen=[]),dict(seen=[w['end']+1]),dict(projected=False),dict(stages=[]),
                    dict(seen=w['seen']*2),dict(end=w['end']+1)):
            # Synthetic variations of the coverage metadata only.
            obj.window=dict(w,**bad, **({} if 'stages' in bad else {'stages':[]}
                if 'task' in bad else {}))
            assert obj.actor(cid,'move',{})==receipt
        obj.window=w
        obj.unknown=True
        assert obj.actor(cid,'move',{})==receipt
        obj.unknown=False
        obj.picture=False
        assert obj.actor(cid,'move',{})==receipt
        obj.window=None
        assert obj.actor(cid,'move',{})==receipt
    return summary


def check(tag, version, cutoff):
    run,raw,manifest,reg,ev,all_rows=subset(tag,version)
    gen=calls(run,ev)
    with TemporaryDirectory() as d:
        root=Path(d)/run
        root.mkdir()
        for key,b in raw.items():
            if key.startswith('r05-frame-') and int(key[10:-4])<=cutoff:
                (root/key).write_bytes(b)
        # Simulate original monotonic host time, never compare to this boot.
        stamp=one(r['ns'] for r in map(json.loads,raw['clock.jsonl'].splitlines())
                  if r['kind']=='publish' and r['step']==cutoff)
        rows=[]
        with patch('rua_r07cm.gallery.monotonic_ns',return_value=stamp):
            for args in ([dict(overview='agentview')] if tag=='R07S203' else [
                    dict(overview='agentview'),dict(overview='agentview',from_step=57),
                    dict(overview='robot0_eye_in_hand')]):
                grid,sources,png=frames(root,args,native=True)
                assert accepted_size(png)
                raster=Image.open(BytesIO(png))
                assert raster.size==(384,384)
                w,h=grid['tile_wh']
                for i,s in enumerate(sources):
                    key=s['key']
                    b=raw[f'r05-frame-{key}.npz']
                    assert 'sha256:'+sha(b)==s['evidence']
                    with np.load(BytesIO(b),allow_pickle=False) as z:
                        ref=Image.fromarray(z[args['overview']]).resize((w,h),Image.Resampling.BOX)
                    y,x=divmod(i,grid['columns'])
                    block=raster.crop((x*w,y*h,(x+1)*w,(y+1)*h))
                    assert block.tobytes()==ref.tobytes() and sha(block.tobytes())==s['tile_sha256']
                rows.append(dict(args=args,**grid))
                if tag=='R07S203':
                    old,_,wrong=frames(root,args)
                    assert old==one(ev['gallery_prepared'])['grid'] and not accepted_size(wrong)
                elif args.get('from_step'):
                    assert grid['steps']==[60,65]
                    (OUT/'two-visible-samples.png').write_bytes(png)
    if tag=='R07S205R':
        m=one(r for r in gen if r['start']==56)
        assert m['info']['recorded_steps']==[60,65] and m['info']['automatic_projection_step']==65
    print(tag,len(gen),[x['steps'] for x in rows],flush=True)
    return dict(run=run,sha=manifest,scope=gen,regenerated=rows,model_requests=0,
                physical_steps=0,contract='size only; no template or delivery claim')


if __name__=='__main__':
    save('projection.json',{s:check(s,v,n) for s,v,n in
         [('R07S203','2e5d7dd1',35),('R07S205R','28e8092f',65)]})
