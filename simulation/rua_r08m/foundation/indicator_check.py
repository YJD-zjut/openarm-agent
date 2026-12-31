"""Three synthetic exposures. No inference, no autonomous score or actor hints."""
import json
import os
from pathlib import Path
import sys
import io
import base64
from hashlib import sha256
from PIL import Image
import numpy as np
from backend import put
from .controls import main,load
from .indicator import CASES,Fixture,TASK
from .signals import recall


def images(d):
    return [base64.b64decode(v['image_url']['url'].split(',')[1],validate=True)
        for m in d['messages'] if isinstance(m['content'],list)
        for v in m['content'] if v['type']=='image_url']


def compare(old,second):
    out=Path(os.environ['R04_OUTPUT'])
    by_case={}
    first=None
    rows=[]
    for case in CASES:
        path=main(old,second,'visual',fixture=Fixture,case=case)
        run=path.name
        ref=load(path/'1.request.json')
        for msg in ref['messages']:
            assert 'fixture_config' not in str(msg) and 'block1' not in str(msg)
        result=load(path/'events.json')['calls'][1]['result']
        assert 'feedback_during' in result and 'feedback_end' in result
        stamps=[]
        pairs=[]
        for e in ('feedback_during','feedback_end'):
            sid=result[e]['evidence_id']
            stamps.append(result[e]['sim_s'])
            pairs.append([base64.b64decode(recall(path,sid,c)['_images'][-1]['image_url']['url'].split(',')[1])
                          for c in ('d415','d435')])
        assert images(load(path/'2.request.json'))==pairs[0]
        assert images(load(path/'3.request.json'))[-4:]==sum(pairs,[])
        frames=images(ref)+sum(pairs,[])
        assert len(frames)==6
        by_case[case]=[np.asarray(Image.open(io.BytesIO(b)).convert('RGB'))for b in frames]
        events=list(map(json.loads,(path/'indicator.jsonl').read_text().splitlines()))
        assert len(events)==2 and events[0]['sim_s']<stamps[0]<events[1]['sim_s']<stamps[1]
        row=dict(case=case,run=run,events=events,sim_s=stamps,
            png=[sha256(b).hexdigest() for b in frames],
            matched_rows=load(out/'control.json')['matched_physics_rows'])
        rows.append(row)
        if case=='steady':
            first=ref
        assert ref['tools']==first['tools'] and ref['messages'][0]==first['messages'][0]
    for row in rows:
        delta=[int(np.any(a!=b,axis=2).sum()) for a,b in zip(by_case['steady'],by_case[row['case']])]
        row['changed_pixels']=delta
        assert not any(delta[:2]+delta[4:]) and (delta[2]>0)==(row['case']!='steady')
        print(row['case'],delta)
    put(out/'optical.json',dict(rows=rows,order='initial/during/end x (chest,wrist)',
        diagnostic='same first motion from E5, protocol fixture not autonomous',next_task=TASK))


if __name__=='__main__':
    compare(*map(Path,sys.argv[1:]))
