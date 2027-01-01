"""Offline OF163–178. Check evidence delivery, not an agent or an online judge."""
import json
import sys
from hashlib import sha256
from io import BytesIO

import numpy as np
from PIL import Image

from .episode_check import check
from .gap_audit import records
from .routing_audit import shadow
from .light_review import row
from .trace_view import PREFIX, REMINDER, referenced, quote_request


def inspect(tag):
    r,_,get=records(tag)
    v=shadow(tag)
    l=row(tag,delivery=True)
    profile=r['binding']['history']
    echo=profile in ('cue','watch_cue')
    check(r['binding']['feedback']==('visual' if profile=='watch_cue' else 'samples') and
          l['code']==v['commit'] and v['run']==l['run'],'episode')
    trace=list(map(json.loads,get('runtime.jsonl').splitlines()))
    copied=[(e['turn'],e['attempt']) for e in trace if e['event']=='task_copy']
    marks=[e for e in trace if e['event']=='same_op_view']
    refs={}
    attached=[]
    for h in r['history']:
        if h['role']=='proposal':
            check(profile=='watch_cue' and h['role']=='proposal','extra reader')
            continue
        check(h['role']=='actor','unsubmitted')
        i=h['turn']
        q=json.loads(get(f'{i}.request.json'))
        ms=q['messages']
        check(sha256(json.dumps(q,allow_nan=False).encode()).hexdigest()==h['input_sha'],'request')
        for m in ms:
            if m['role']=='tool':
                tool=json.loads(m['content'])
                if tool.get('snapshot_id') and tool.get('surfaces'):
                    key=m['tool_call_id']
                    check(refs.setdefault(key,tool)==tool,'different receipt')
        blocks=[(index,n) for index,m in enumerate(ms) if isinstance(m.get('content'),list)
                for n,c in enumerate(m['content']) if c.get('text','').startswith(PREFIX)]
        quotes=[(index,n) for index,m in enumerate(ms) if isinstance(m.get('content'),list)
                for n,c in enumerate(m['content']) if c.get('text','').startswith(REMINDER)]
        if quotes:
            check(echo and blocks and quotes==[(len(ms)-1,len(ms[-1]['content'])-1)],'extra task')
        if blocks:
            count=2 if echo else 1
            check(blocks==[(len(ms)-1,len(ms[-1]['content'])-count)] and
                  (echo or profile=='surface'),'stale annotation')
            orig=ms[:-1]+[dict(ms[-1],content=ms[-1]['content'][:-count])]
            expected,info=referenced(orig,refs)
            if echo:
                check(quotes and ms[-1]['content'][-1]['text']==REMINDER+l['task'],'task provenance')
                expected=quote_request(expected,[l['task']],l['task'])
            check(expected==ms and info,'rebuild')
            attached.append(dict(turn=i,attempt=info['attempt_id'],sources=info['evidence_ids'],
                                 at_s=info['at_s'],anchor=info['anchor_snapshot'],
                                 times_s=info['sample_s'],regions=info['regions'],
                                 submitted=bool(h.get('submit_ns'))))
        elif profile=='surface' or echo:
            check(referenced(ms,refs)[1] is None,'missing chart')
    check([(e['turn'],e['attempt'],e['sources']) for e in marks]==
          [(e['turn'],e['attempt'],e['sources']) for e in attached],'annotation delivery')
    check(copied==([(a['turn'],a['attempt']) for a in attached] if echo else []),'task copies')
    p=l['physical']
    obs=l['motion']
    with np.load(BytesIO(get('physics.npz'))) as m:
        data={k:m[k] for k in ('time','qpos','qvel','ctrl')}
    return dict(**(dict(clock=v['clock'],copied=copied) if echo else {}),tag=tag,run=r['run'],build=v['commit'],history=r['binding']['history'],
        condition=r['binding']['fixture'],task=l['task'],stop=l['stop'],controller_isolated=v['isolated'],cost=l['cost'],
        total_integrations=r['physical']['total_integrations'],views=attached,
        images_at_start=r['history'][0]['image_sha'],source=v['event_captures'],
        pad_contact_samples=l['objects_contact_steps'],motion=obs,proposals=v['proposals'],
        first_carry_s=v['first_two_pad_without_support'],periods=p),data


def compare(all_data):
    prefix=min(len(arr['time']) for arr in all_data)
    first=all_data[0]
    for d in all_data[1:]:
        for k in first:
            n=prefix
            mask=(first[k][:n]!=d[k][:n]).reshape(n,-1).any(axis=1)
            if mask.any():
                prefix=min(prefix,int(mask.argmax()))
        check(prefix>0,'initial state')
    return dict(rows=prefix,keys=list(first),last_time_s=float(first['time'][prefix-1]))


def visual(a,b):
    """Different rendering and different inference input are not equivalent."""
    def image(item):
        s=item['source'][0]  # first actual camera exposure, not all frames
        _,_,get=records(item['tag'])
        png=get('feedback/'+s['source']+'/d415.png')
        check(sha256(png).hexdigest()==s['image'],'captured image')
        with Image.open(BytesIO(png)) as im:
            x=np.asarray(im.convert('RGB'),dtype=np.int16)
        chart=[r['rgb'] for op in item['motion'] for r in op['frames'] if r['sensor']==s['source']]
        return x,chart
    x,u=image(a)
    y,v=image(b)
    err=np.abs(x-y)
    return dict(ids=[a['tag'],b['tag']],same_instruction=a['task']==b['task'],
                pixels_changed=int((err.max(axis=2)>0).sum()),max_abs=int(err.max()),
                region_RGB=[u,v],first_actor_after=[r['source'][0]['turn'] for r in (a,b)])


if __name__=='__main__':
    check(__debug__ and len(sys.argv)>1,'provide closed run ids')
    runs,data=zip(*(inspect(t) for t in sys.argv[1:]))
    check(len({r['build'] for r in runs})==1,'shared build')
    check(all(r['images_at_start']==runs[0]['images_at_start'] for r in runs),'initial image set')
    print(json.dumps(dict(initial_equal=compare(data),runs=runs,
                          pairs=[visual(a,b) for a,b in zip(runs[::2],runs[1::2])]),ensure_ascii=False,indent=1,allow_nan=False))
