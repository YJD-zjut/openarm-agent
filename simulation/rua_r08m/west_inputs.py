"""Close the R08 E5/E6 comparison on archived model inputs only.

Robot actions and their physical results are accounted in effects/windows.
The fields below describe delivered feedback and *subsequent* responses.
"""
import base64
from collections import Counter
import hashlib
import io
import json
import os
from pathlib import Path
import sys

from PIL import Image


def read(p):
    return json.loads(p.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pixels(data):
    with Image.open(io.BytesIO(data)) as im:
        return sha(im.convert('RGB').tobytes())


def evaluate(run,post):
    audit=read(post/'audit.json')
    doc=read(run/'events.json')
    assert audit['run']==run.name and len(audit['requests'])==len(doc['requests'])
    source={}
    for cam in ('d415','d435'):
        for p in run.glob('*'+cam+'.png'):
            sid=p.stem[:-len(cam)]
            source[(sid,cam)]=pixels(p.read_bytes())
    turns=[]
    actions=[]
    def latest(x):
        return {k:x.get(k) for k in ('dispatched','attempt_id','operation_number','status','reason','partial',
            'gripper_outcome','stages','observation_before','halted','local_search',
            'supplied_after_operation','last_operation_number','measured_reference','snapshot_id') if k in x}
    for i,record in enumerate(audit['requests']):
        assert i==record['turn']
        p=run/f'{i}.request.json'
        q=read(p)
        r=read(run/f'{i}.response.json')
        rid=record['request_id']
        assert rid==r['client_request_id'] and r['delivery']=='reply_received'
        actual=post/'vlm-server/service'
        assert read(actual/f'{rid}.wire.json')==dict(q,client_request_id=rid)
        frame=actual/f'{rid}.prefill.json'
        pre=read(frame) if frame.exists() else None
        if pre:
            assert pre['identity']['request_id']==rid
        image_count=sum(z.get('type')=='image_url' for m in q['messages']
                        if isinstance(m.get('content'),list) for z in m['content'])
        cmd=(r.get('choices') or [{}])[0].get('message') or {}
        requests=cmd.get('tool_calls') or []
        names=[x['function']['name']for x in requests]
        turn=dict(i=i,request_id=rid,sha=sha(p.read_bytes()),input_ids_sha=pre['ids_sha256'] if pre else None,
                  prompt_tokens=pre['prompt_length'] if pre else None,images=image_count,
                  template=pre['template_sha256'] if pre else None,
                  content_sha=sha((cmd.get('content') or '').encode()) if cmd else None,tools=names,
                  received=record['phase'],usage=record['usage'])
        if not i:
            turn['settings']={k:v for k,v in q.items()if k not in ('messages','tools')}
            turn['tools_sha']=sha(json.dumps(q['tools'],sort_keys=True).encode())
            turn['tool_count']=len(q['tools'])
        turns.append(turn)
        if i==0:
            assert not [m for m in q['messages'] if m['role']=='tool']
        else:
            by_id={m['tool_call_id']:m for m in q['messages'] if m['role']=='tool'}
            for a in prior:
                if a['call_id'] not in by_id:
                    continue
                feedback=json.loads(by_id[a['call_id']]['content'])
                a.update(next_wire=i,accepted_next=bool(cmd),receipt=latest(feedback))
                for field in ('error','body_measurement','finger_slides_m','actual_base','current_camera_snapshot_id'):
                    v=feedback.get(field)
                    if field=='body_measurement' and isinstance(v,dict):
                        v={k:v[k] for k in ('finger_contacts','operation_number','sim_time')if k in v}
                    if v is not None:
                        a['receipt'][field]=v
                if a['tool']=='get_robot_snapshot' and feedback.get('snapshot_id'):
                    sid=feedback['snapshot_id']
                    cams={}
                    for m in q['messages']:
                        if m['role']!='user' or not isinstance(m.get('content'),list):
                            continue
                        cam=None
                        for z in m['content']:
                            if z.get('type')=='text':
                                cam=z['text']
                            if z.get('type')=='image_url' and (sid,cam) in source:
                                raw=base64.b64decode(z['image_url']['url'].split(',',1)[1],validate=True)
                                digest=pixels(raw)
                                if digest==source[sid,cam]:
                                    cams[cam]=digest
                    a['matched_pixels_by_camera']=cams
        prior=[]
        for x in requests:
            arg=x['function']['arguments']
            try:
                args=json.loads(arg)
            except (TypeError,ValueError):
                args={'non_json':True}
            a=dict(i=i,tool=x['function']['name'],call_id=x['id'],next_wire=None,
                   params={k:args[k] for k in ('frame','action','gripper_command','contact_ref',
                       'after_operation','snapshot_id','translation_m','assessment','x_m','y_m',
                       'preview_id','index','view') if k in args})
            actions.append(a)
            prior.append(a)
    delivered=[a for a in actions if a.get('accepted_next')]
    assert all(x['next_wire']==x['i']+1 for x in delivered)
    transition=Counter(a['receipt'].get('error') for a in delivered
                       if isinstance(a['receipt'].get('error'),str))
    return dict(run=run.name,followups=doc.get('research_followups',[]),termination=doc['termination'],
                counts=dict(proposed=len(actions),echo_with_next_response=len(delivered),
                    dual_rgb=sum(len(a.get('matched_pixels_by_camera',{}))==2 for a in delivered),
                    local_search=sum('local_search' in a['receipt'] for a in delivered),
                    measured_reference=sum('measured_reference' in a['receipt'] for a in delivered),
                    assessment_holding=sum((a['params'].get('assessment') or {}).get('holding_state')=='holding'
                                           for a in actions),echoed_errors=transition),
                inputs=turns,actions=actions,
                scope='0-based turns. An echo in a failed next request is not confirmed model uptake. '
                      'Matching camera pixels need not be unique. Estimates and self-reports are not physical state.')


if __name__=='__main__':
    jobs=Path(sys.argv[1])
    dest=Path(os.environ['R04_OUTPUT'])
    items=[]
    for n,path in enumerate(sys.argv[2:],5):
        obj=evaluate(Path(path),jobs/f'M05-R08POST{n}')
        (dest/f'E{n}.json').write_text(json.dumps(obj,indent=2,allow_nan=False))
        print(n,obj['counts'],flush=True)
        items.append(obj['inputs'])
    a,b=items
    report={k:a[0][k]==b[0][k] for k in ('sha','input_ids_sha','template','tools_sha','settings','content_sha')}
    report.update(first_different_tool_turn=next((x['i']for x,y in zip(a,b) if x['tools']!=y['tools']),None),
                  same_series_length=len(a)==len(b))
    (dest/'first.json').write_text(json.dumps(report,indent=2))
    print(report)
