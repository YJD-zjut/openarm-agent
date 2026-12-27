"""Identify the actual exposure and the independently available routes to it.

The offline cube projection never enters the interface, controller or prompts.
The checks distinguish the exact gallery, original images, latest automatic
handoff, appearances in regular snapshots and the next non-read dispatch.
"""
from base64 import b64decode
from io import BytesIO
import json
import sys
from collections import defaultdict

import numpy as np
from PIL import Image

from .panda_region import complete, rows, sha, save, exposure
from rua_r07m.panda import signal


def images(w):
    for m in w['messages']:
        body=m.get('content')
        if isinstance(body,list):
            desc=' '.join(c['text'] for c in body if c['type']=='text')
            for c in body:
                if c['type']=='image_url':
                    data=b64decode(c['image_url']['url'].split(',')[1],validate=True)
                    yield desc,data,np.asarray(Image.open(BytesIO(data)))


def inspect(tag, version):
    r,(ev,raw,turns,calls,echoes)=complete(tag,version)
    p=r['physical']
    frames=r['frames']
    signal_center=rows(raw['evaluation/a11.jsonl'])[0]['objects']['21']['xyz']
    snapshots=[]
    for e in ev['sample']:
        f=exposure(raw,e)
        snapshots.append(dict(id=e['snapshot_id'],hashes=[sha(f[k].tobytes()) for k in
                ('agentview','robot0_eye_in_hand')],sim_s=e['state']['time'],step=e['state']['steps'],
                central=signal(f,signal_center),seen_in=[]))
    all_images=defaultdict(list)
    unaccounted=[]
    observations=[]
    permission=[]
    for i,turn in turns.items():
        wire=json.loads(raw[f'{i}.wire'])
        visible=next((t['function'] for t in wire['tools'] if t['function']['name']=='sensor_history'),None)
        permission.append([i, bool(visible), bool(visible and 'overview' in visible['parameters']['properties'])])
        for desc,b,a in images(wire):
            h=sha(a.tobytes())
            all_images[sha(b)].append(i)
            assert a.shape==(384,384,3)
            matches=[n for n,f in frames.items() if h in f['image_sha256']]
            known=False
            for s in snapshots:
                if h in s['hashes']:
                    s['seen_in'].append(i)
                    known=True
            if not known and not matches and not any(sha(b)==e['grid']['image_sha256'] for e in ev['gallery_prepared']):
                unaccounted.append([i,h,desc[:90]])
            observations.append([i,h,matches])
    reads=[]
    for cid,v in calls.items():
        if v['tool']=='sensor_history':
            record=dict(v,cid=cid,echo=echoes.get(cid))
            for event in ev['gallery_prepared']:
                if event['call_id']!=cid:
                    continue
                digest=event['grid']['image_sha256']
                record.update(grid=event['grid'],png_in=all_images[digest],sources=event['sources'])
                for source in event['sources']:
                    key=source['key']
                    assert frames[key]['publish_ns']<=event['started_ns']
                    assert frames[key]['evidence']==source['evidence']
                    if record['png_in']:
                        assert turns[record['png_in'][0]]['preflight_ns']>event['ready_ns']
            reads.append(record)
    seq=[]
    for oid,m in p['operations'].items():
        if 'turn' not in m:
            continue
        summary=dict(operation=oid,turn=m['turn'],action=m['action'],start=m['start'],end=m['end'],
                     command=m['cmd'],before=m['start_contact'],first_input_ns=m['first_input_ns'],
                     available=m['served'],applied=m['measured_steps'],first_echo=m['echo_turn'],
                     y0=m['object_start'][1],y1=m['object_end'][1])
        seq.append(summary)
    r.update(published_rgb=[[i,f['check']['median_rgb'],f['main_turns'][:1]] for i,f in frames.items()],
             sensor_history=reads,exposed=permission,observations=observations,
             unmatched=unaccounted,snapshots=snapshots,actions=seq, main_commands=len(seq))
    print('history',tag,permission[0],'queried',[(e['turn'],e['args'],e.get('png_in')) for e in reads],
          'unmatched',len(unaccounted),'renderer',r['renderer'],flush=True)
    save(tag+'.json',r)
    return r


if __name__=='__main__':
    version=sys.argv[1]
    previous=None
    for tag in sys.argv[2:]:
        r=inspect(tag,version)
        if previous:
            for k in ('xml','start_rgbd','task_hash'):
                assert previous[k]==r[k]
        previous=r
