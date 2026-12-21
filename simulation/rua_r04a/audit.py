"""Offline, original model template vs client wire and next-turn receipt. No policy."""
import base64
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path

ROOT = Path(os.environ['OPENARM_SIM_ROOT'])/'R04M-jobs'
WATCH = {'watch_camera','watch_pixel','read_watch_images','read_watch','stop_watch'}

def read(p):
    return json.loads(p.read_bytes())

def audit(tag):
    label, rid = (ROOT/('R04M-'+tag)/'log').read_text().splitlines()[0].split()
    assert label == 'R04M-'+tag
    p = Path('runs')/rid
    ev = read(p/'events.json')
    receipts, absent, images, hints = [], [], [], []
    rejects, feedback = [], []
    for i in range(len(ev['requests'])):
        q = read(p/f'{i}.request.json')
        r = read(p/f'{i}.response.json')
        assert WATCH <= {f['function']['name'] for f in q['tools']}
        prompt = r.get('template')
        if prompt is None:
            absent.append(i)
            continue
        assert all('"name": "'+n+'"' in prompt for n in WATCH)
        assert q['messages'][0]['content'] in prompt
        if '普通get_robot_snapshot只采调用时刻' in prompt: hints.append(i)
        delivered = [base64.b64decode(part['image_url']['url'].split(',')[1])
                     for m in q['messages'] if isinstance(m['content'],list)
                     for part in m['content'] if part['type']=='image_url']
        assert len(delivered)==r['images']==prompt.count('<|image_pad|>')
        receipts.append(i)
        for c in ev['calls']:
            if c['i']==i-1 and c['tool']=='get_robot_snapshot' and 'snapshot_id' in c['result']:
                sid=c['result']['snapshot_id']
                body=read(p/(sid+'.body.json'))['measurement']
                assert body['state_id']==sid
                pair=[(p/(sid+cam+'.png')).read_bytes() for cam in ('d415','d435')]
                assert delivered[-2:]==pair
                images.append(dict(request=i,sid=sid,t=body['time_s'],
                                   hashes=[sha256(x).hexdigest() for x in pair],generated=bool(r.get('usage'))))
            if c['result'].get('error')!='operation_identity':
                continue
            if c['i']==i:
                args,=[json.loads(t['function']['arguments']) for t in r['choices'][0]['message']['tool_calls'] if t['id']==c['id']]
                assert c['result']['dispatched'] is False
                rejects.append(json.dumps(args,sort_keys=True))
            if c['i']==i-1 and c['result']['detail'] in prompt:
                feedback.append(i)
    counts=Counter(c['tool'] for c in ev['calls'] if c['tool'] in WATCH)
    return dict(run=rid,requests=len(ev['requests']),system_hints=len(hints),templates=len(receipts),missing=absent,
                frames=images,watch_calls=dict(counts),identity_refusals=len(rejects),
                unique_arguments=len(set(rejects)),feedback_visible=feedback,
                termination=ev['termination'])

if __name__=='__main__':
    rows={}
    for n in range(5,15):
        tag=f'A{n:02}'
        a=rows[tag]=audit(tag)
        print(tag,a['system_hints'],a['templates'],a['requests'],a['watch_calls'],a['identity_refusals'],a['unique_arguments'],
              len(a['feedback_visible']),[round(item['t'],3) for item in a['frames']])
    (Path(os.environ['R04_OUTPUT'])/'summary.json').write_text(json.dumps(rows,indent=2))
