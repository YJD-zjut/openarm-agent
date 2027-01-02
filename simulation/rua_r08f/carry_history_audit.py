"""Offline only. What reached the reporter, and what moved during the first task?"""
import base64
from collections import Counter
import gzip
import hashlib
import io
import json
import math
import sys
from general09 import patches
from .area_probe import fact
from .gap_audit import records
from .drift_probe import frame
from .follow import pixels


def continuous_hold(get,step,landing):
    """Independent accounting of every solved millisecond through replan."""
    from plan import PADS
    from model import make
    resumed=step.get('resumed')
    if not resumed or resumed['tool']!='place_on_support':return
    follow=next((v for v in landing['carries'] if v['turn']==resumed['turn'] and
                 'lower' in v['stages']),None)
    if not follow:return
    stages=json.loads(get('stages.json'))
    lower=next(s['initial_time'] for s in stages if s['label']=='lower' and
               s['initial_time']>follow['begin_s'])
    m=make(json.loads(get('config.json')))
    pads={m.geom(k).id for k in PADS}
    bounds=[step['begin_s'],step['stopped_s'],follow['begin_s'],lower]
    with gzip.GzipFile(fileobj=io.BytesIO(get('solve.jsonl.gz'))) as f:
        rows=[a for line in f if (a:=json.loads(line))['target']=='block0' and
              bounds[0]<=a['solve_s']<lower]
    assert len(rows)==round((lower-bounds[0])*1000)
    assert all(abs(a['solve_s']-bounds[0]-i*.001)<1.e-7 for i,a in enumerate(rows))
    result=[]
    for x,y in zip(bounds,bounds[1:]):
        part=[r for r in rows if x<=r['solve_s']<y]
        paired=sum({g for c in r['contacts'] if c['role']=='hand'
                    for g in c['geom'] if g in pads}==pads for r in part)
        other=sum(any(c['role']!='hand' for c in r['contacts']) for r in part)
        result.append(dict(start_s=x,end_s=y,ticks=len(part),both_pads=paired,non_hand=other))
    return result


def review(tag):
    h,d,get=records(tag)
    assert h['landing']['carries']
    p=h['physical']['periods'][0]
    step=h['landing']['carries'][0]
    assert step['begin_s']<p['end']
    turn=step['turn']+1
    wire=fact(tag,str(turn)+'.wire')
    log=fact(tag,str(turn)+'.log')
    assert log['submitted'] and log['terminal']=='received'
    data=wire['messages']
    r,=[c['result'] for m in data if m['role']=='tool'
        for c in json.loads(m['content']).get('components',[]) if c['id']==step['cid']]
    hashes=[hashlib.sha256(base64.b64decode(k['image_url']['url'].split(',')[1],validate=True)).hexdigest()
            for m in data if isinstance(m.get('content'),list) for k in m['content'] if k.get('image_url')]
    assert hashes==log['image_sha']
    sid=step['samples'][0]['anchor']
    assert sid==r['observation_before']
    images=[]
    keys=[sid,*[v['evidence_id'] for v in step['samples']]]
    if r.get('feedback_end'):
        keys.append(r['feedback_end']['evidence_id'])
    else:
        # OF381: actor disabled after-return images. Do not treat control
        # samples as delivered camera feedback or invent a final exposure.
        calls=json.loads(get('events.json'))['calls']
        changes=[x['result']['motion'] for c in calls if c['i']<=step['turn']
                 for x in c['result'].get('components',[]) if x['tool']=='feedback_settings'
                 and 'motion' in x['result']]
        assert changes and changes[-1]=='off'
    for key in keys:
        if key==sid:
            for suffix in ('.json','d415.npy'):get(key+suffix)
            f,t=frame(d,key)
            raw=get(key+'d415.png')
        else:
            name='feedback/'+key+'/'
            get(name+'source.json')
            get(name+'d415.npz')
            raw=get(name+'d415.png')
            f,meta=pixels(d,key)
            assert meta['public']['attempt_id']==r['attempt_id'] and meta['call_id']==step['cid']
            t=meta['public']['sim_s']
        digest=hashlib.sha256(raw).hexdigest()
        rows=[{k:s[k] for k in ('top','rgb','span','edge','pixels')} for s in patches(f,'d415')]
        images.append(dict(id=key,sim_s=t,sha256=digest,on_wire=digest in hashes,patches=rows))
    with gzip.GzipFile(fileobj=io.BytesIO(get('solve.jsonl.gz'))) as f:
        blue=[a for line in f if (a:=json.loads(line))['target']=='block1' and p['start']<=a['solve_s']<p['end']]
    assert all(x['run']==d.name for x in blue) and len(blue)==p['objects']['block1']['solve_count']
    text=[m['content'] for m in json.loads(get('history.json'))
          if m['role']=='assistant' and not m.get('tool_calls') and isinstance(m.get('content'),str)]
    phases=dict(samples=len(blue),no_contact_steps=sum(not x['contacts'] for x in blue),
       contacts=dict(Counter(c['role']for a in blue for c in a['contacts'])),
       min_center_to_requested_xy_mm=min(1000*math.dist(step['xy'],x['xyz_m'][:2])
           for x in blue if x['solve_s']>=step['begin_s']),
       final_center_to_requested_xy_mm=1000*math.dist(step['xy'],blue[-1]['xyz_m'][:2]))
    return dict(tag=tag,run=d.name,turn=turn,primary_receipt=step['cid'],camera='d415',
                evidence_on_receipt=r.get('scene_changes'),frames=images,blue_first_task=phases,
                through_replan=continuous_hold(get,step,h['landing']),
                public_reports=text,scope='Positions from optical patches. Object names, distances and '
                'contacts only in offline audit. A wire image does not establish model recognition.')


if __name__=='__main__':
    assert __debug__
    print(json.dumps(review(sys.argv[1]),ensure_ascii=False,allow_nan=False,indent=1))
