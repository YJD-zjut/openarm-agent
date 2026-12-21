"""Evaluate recorded decisions separately from physical effects. No inference or integration."""
import gzip
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import numpy as np

def read(p):
    return json.loads(p.read_bytes())

def audit(p):
    events=read(p/'events.json')
    reqs=sorted(p.glob('*.request.json'),key=lambda f:int(f.name.split('.')[0]))
    assert len(reqs)==len(events['requests'])
    calls={}
    captures=[]
    totals=dict(prompt_tokens=0,completion_tokens=0,total_tokens=0)
    for reqfile in reqs:
        k=int(reqfile.name.split('.')[0])
        req=read(reqfile)
        response=read(p/f'{k}.response.json')
        if response.get('usage'):
            for f in totals:totals[f]+=response['usage'][f]
        for call in response.get('choices',[{}])[0].get('message',{}).get('tool_calls',[]):
            assert call['id'] not in calls
            calls[call['id']]=(call['function']['name'],json.loads(call['function']['arguments']),k)
    selected=[]
    for c in events['calls']:
        n,a,i=calls[c['id']]
        assert n==c['tool'] and i==c['i']
        if n in ('prepare_grasp_preview','select_contact','watch_camera','watch_pixel','read_watch','read_watch_images'):
            selected.append(dict(tool=n,args=a,result_status=c['result'].get('status'),
                                 error=c['result'].get('error'),i=i))
        if n=='get_robot_snapshot' and c['result'].get('snapshot_id'):
            sid=c['result']['snapshot_id']
            body=read(p/(sid+'.body.json'))['measurement']
            assert body['state_id']==sid
            surfaces=read(p/(sid+'.surfaces.json'))
            camera=[]
            for cam in ('d415','d435'):
                b=(p/(sid+cam+'.png')).read_bytes()
                camera.append(dict(camera=cam,png_sha256=sha256(b).hexdigest(),
                                   surfaces=[dict(rgb=s['rgb'],uv=s['uv']) for s in surfaces[cam]]))
            next_req=read(p/f'{i+1}.request.json')
            delivered=[sha256(base64.b64decode(z['image_url']['url'].split(',')[1])).hexdigest()
                       for z in next_req['messages'][-1]['content'] if z.get('type')=='image_url']
            assert [x['png_sha256'] for x in camera]==delivered[-2:]
            next_reply=read(p/f'{i+1}.response.json')
            encoded=bool(next_reply.get('choices')) and not next_reply.get('error')
            captures.append(dict(request=i,snapshot=sid,t=body['time_s'],cameras=camera,
                                 next_inference=i+1,next_model_reply_received=encoded))
    assert totals['prompt_tokens']+totals['completion_tokens']==totals['total_tokens']
    layers=read(p/'layers.json')
    if events['termination'] in ('execution_unknown','safety_stop') and not (p/'window.json').exists():
        window=None  # study.run deliberately skips post-stop integration
    else:
        window=read(p/'window.json')
    fixture_path=p/'fixture.jsonl'
    fixture=[json.loads(b) for b in fixture_path.read_bytes().splitlines()] if fixture_path.exists() else []
    hist=read(p/'history.json')
    answer=hist[-1].get('content') if hist[-1]['role']=='assistant' else None
    r=dict(run=p.name,termination=events['termination'],requests=len(reqs),tokens=totals,
           sim_end=events['sim_s'],wall_s=events['wall_s'],captures=captures,
           selections=selected,used_recording=any(c[0] in ('watch_camera','watch_pixel') for c in calls.values()),
           fixture=fixture,physical=layers['physical'],strict=layers['registered'],answer=answer,
           receipt_statuses=layers['termination']['receipts'],last_window=None if window is None else dict(T1=window['T1']['t'],T2=window['T2']['t'],
               locked=[window[k]['locked'] for k in ('T1','T2')],interrupted=window['interrupted']))
    print(p.name,r['requests'],totals['total_tokens'],r['termination'],r['strict'],r['used_recording'],
          [(c['request'],round(c['t'],4)) for c in captures],r['last_window'])
    return r

if __name__=='__main__':
    for p in map(Path,sys.argv[1:]):
        r=audit(p)
        (Path(os.environ['R04_OUTPUT'])/(p.name+'.json')).write_text(json.dumps(r,indent=2,allow_nan=False))
