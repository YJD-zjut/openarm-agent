"""One registered real CLIPSeg diagnostic on a fixed, already recorded prefix.

Use a reader lock to observe a full optional poll between user requests.
The observer controls neither live request priority nor the motor loop.
"""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import shutil
from threading import current_thread,Event
from time import monotonic_ns
from tempfile import TemporaryDirectory
from sys import argv

import numpy as np
from PIL import Image

from .focus import location,SpatialTimeline,SeparatePreparation
from .late_check import OUT
from rua_r06m.clip_local_service import Resident
from rua_r07bm.effects import read,sha,lines
from rua_r07bm.reader import Reader


class Seen:
    timeline=SpatialTimeline
    wake=None

    def _poll(self):
        row=super()._poll()
        if current_thread() is self.thread and self.wake is not None:
            self.wake.set()
        return row

    def after_tick(self):
        wake=Event()
        with self.lock:
            self.wake=wake
        while not wake.wait(.2):
            if self.failure or not self.thread.is_alive():
                raise RuntimeError('reader exited or quarantined')
        with self.lock:
            self.wake=None
            assert not self.failure
            return self.index.summary()['through_revision']


class Prior(Seen,Reader):
    pass


class Split(Seen,SeparatePreparation):
    pass


def records(root,stream,client,start):
    """Independently compare the actual service raw bytes with the selected packet."""
    svc=OUT/'service'
    by_state={p['state_id']:p for p in stream}
    evidence=[]
    for rec in client.records[start:]:
        rid=rec['request_id']
        q=read(svc/(rid+'.wire.json'))
        r=read(svc/(rid+'.response.json'))
        assert q['description']==r['description'] and q['client_request_id']==rid==r['client_request_id']
        assert q['source']==r['source'] and not r['grasp_authorized'] and rec['delivered']
        pic=b64decode(q['image_base64'],validate=True)
        assert sha(pic)==q['image_sha256']==r['image_sha256']
        pkt=by_state[q['source']['snapshot_id']]
        b=(root/'stream'/pkt['file']).read_bytes()
        assert 'sha256:'+sha(b)==pkt['evidence']
        with np.load(BytesIO(b),allow_pickle=False) as z:
            assert np.array_equal(np.array(Image.open(BytesIO(pic))),z['rgb'])
        prob=b64decode(r['probability_npz_base64'],validate=True)
        with np.load(BytesIO(prob),allow_pickle=False) as z:
            assert sha(z['probability'].astype('<f4').tobytes())==r['probability_array_sha256']
        evidence.append(dict(request=rid,rev=pkt['revision'],image=sha(pic),query=q['description'],
                             array=r['probability_array_sha256'],gpu_peak=r['gpu_peak_allocated_bytes'],
                             inference_s=r['inference_s'],index=r['forward_index']))
    return evidence


def arm(tag,mode,cls,base,client,origin,focus,samples):
    root=base/tag/origin.name
    (root/'stream').mkdir(parents=True)
    prefix=b''.join((origin/'stream.jsonl').read_bytes().splitlines(keepends=True)[:len(samples)])
    (root/'stream.jsonl').write_bytes(prefix)
    for e in samples:
        dest=root/'stream'/e['file']
        shutil.copyfile(origin/'stream'/e['file'],dest)
        assert 'sha256:'+sha(dest.read_bytes())==e['evidence']
    q='red block'
    job=monotonic_ns()
    start=len(client.records)
    reader=cls(root,samples[0]['reference'],('d415',),'d415',dict(index=1),'change',q,client.predict,mode)
    looks=[]
    try:
        assert reader.after_tick()==len(samples)
        for word,point in ((q,focus),(q,focus),('blue block',focus),(q,None)):
            before=len(client.records)
            begin=monotonic_ns()
            project=None if point is None else lambda r:location(r,point)
            answer=reader.read(len(samples),dict(index=2),project=project,query=word)
            after=monotonic_ns()
            assert answer['status']=='read' and answer['authorization'] is None and not answer['executed']
            assert answer['producer_task'] is None and answer['initial_task'] is None
            assert answer['index_task']['index']==1 and answer['consumer_task']['index']==2
            view=answer['review']
            assert view['query']==word
            assert reader.after_tick()==len(samples)
            looks.append(dict(query=word,focus=point,revision=answer['selected_revision'],
                evidence=answer['evidence'],request=view['request_id'],image=view['image_sha256'],
                regions=view['regions'],peak=view['peak_response'],read_ns=after-begin,
                before=before-start,after_tick=len(client.records)-start))
    finally:
        reader.close()
        shutil.copyfile(reader.path,OUT/(tag+'.jsonl'))
    end=monotonic_ns()
    evidence=records(root,samples,client,start)
    used={x['request'] for x in looks}
    for x in looks:
        matching,=[e for e in evidence if e['request']==x['request']]
        x['array']=matching['array']
        assert x['image']==matching['image'] and x['revision']==matching['rev'] and x['query']==matching['query']
    reason={row['result']['backend']['client_request_id']:row['reason']
            for row in lines(reader.path) if row['event']=='prepared'}
    assert len(reason)==len(evidence)
    for r in evidence:
        r.update(reason=reason[r['request']],used=r['request'] in used)
    print(tag,len(evidence),'unique receipts used',len(used),'prepared vs explicit',
          [(x['rev'],x['query'],x['reason'],x['used']) for x in evidence],flush=True)
    return dict(tag=tag,prefix=sha(prefix),run=origin.name,wall_s=(end-job)*1e-9,results=looks,
                service=evidence,unused=len(evidence)-len(used))


def main():
    rec=read(OUT.parent/'I01-R07CY1/L2.json')
    origin=Path('runs')/rec['run']
    inputs=lines(origin/'stream.jsonl')[:rec['timing']['publications']]
    f=rec['request_read']['args']['focus']
    all_runs=[]
    with TemporaryDirectory() as base,Resident(OUT/'service',OUT.name,'cuda',port=int(argv[1])) as client:
        for name,mode,cls in [('demand',False,Prior),('one_slot',True,Prior),('split',True,Split)]:
            row=arm(name,mode,cls,Path(base),client,origin,f,inputs)
            all_runs.append(row)
            (OUT/(name+'.json')).write_text(json.dumps(row,indent=2,allow_nan=False))
    assert len(set(row['prefix'] for row in all_runs))==1
    indexed=[]
    for i in range(len(all_runs[0]['results'])):
        group=[r['results'][i] for r in all_runs]
        indexed.append({k:all(x[k]==group[0][k] for x in group)
                  for k in ('query','focus','revision','evidence','image','array','regions','peak')})
    summary=dict(comparability=indexed,forward_counts=[len(r['service']) for r in all_runs],
                 never_returned=[r['unused'] for r in all_runs],release=read(OUT/'professional-release.json'))
    print(summary,flush=True)
    (OUT/'comparison.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
    assert all(s['query'] and s['image'] and s['evidence'] for s in indexed)


if __name__=='__main__':
    main()
