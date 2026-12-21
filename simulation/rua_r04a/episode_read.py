"""Audit only closed archives; inspect tool delivery, raw images and actuation separately."""
import os,sys,base64,json,hashlib
from collections import Counter
from pathlib import Path
from rua_r04a.reconcile import read,catalog,classify

out=Path(os.environ['R04_OUTPUT'])
def audit(tag):
    gpu='ABCD'.index(tag)
    j=out.parent
    client,score,family=sys.argv[3:6] if len(sys.argv)>3 else ('13','14','11')
    for k in (client,score):
        assert (j/('R04M-'+('RB' if family in ('13','14','15','16','17') else 'RA')+k+tag)/'exit').read_text().strip().endswith(' 0')
    p=Path(sys.argv[1])/(j/('R04M-'+('RB' if family in ('13','14','15','16','17') else 'RA')+client+tag)/'log').read_text().split()[1]
    server=j/f'R04M-SVC{family}G{gpu}/server'
    index=catalog(server)
    stop=read(server/'monitor_stop.json')
    events=read(p/'events.json')
    layers=read(p/'layers.json')
    assert len(index)==stop['pairs']==len(events['requests']) and not stop['pending']
    seen=set();turns=[];calls={}; delivered={};feedback={}
    for i in range(len(index)):
        req=read(p/f'{i}.request.json')
        rep=read(p/f'{i}.response.json')
        key=rep['client_request_id']
        assert key not in seen and req.get('max_tokens') is None and req['temperature']==0
        seen.add(key)
        status=classify(index,req,rep)
        assert status in ('received_model_reply','received_service_failure')
        assert rep['thinking_mode']==(gpu!=3 and family not in ('15','16','17')) and rep['capacity']==262144
        msg=rep.get('choices',[{}])[0].get('message',{})
        for c in msg.get('tool_calls',[]):
            assert c['id'] not in calls
            calls[c['id']]=(i,c['function']['name'],json.loads(c['function']['arguments']))
        images=[]
        for m in req['messages']:
            if m['role']=='tool':feedback.setdefault(m.get('tool_call_id'),i)
            if isinstance(m['content'],list):
                for z in m['content']:
                    if z.get('type')=='image_url':
                        h=hashlib.sha256(base64.b64decode(z['image_url']['url'].split(',')[1])).hexdigest()
                        images.append(h)
                        delivered.setdefault(h,[]).append(i)
        if status=='received_model_reply':assert rep['images']==len(images)
        turns.append(dict(i=i,status=status,key=key,bridge=index[key].stem,usage=rep.get('usage'),
                          images=len(images),seconds=rep.get('seconds'),reason=rep.get('reason')))
    assert seen==index.keys()
    rows=[];caps=[]
    for c in events['calls']:
        i,n,a=calls[c['id']]
        assert n==c['tool'] and i==c['i']
        r=c['result'];error=r.get('error')
        rows.append(dict(i=i,name=n,args=a,feedback_at=feedback.get(c['id']),status=r.get('status'),
                       error=error if isinstance(error,str) else None,issues=r.get('issues'),
                       dispatched=r.get('dispatched'),op=r.get('operation_number')))
        if n=='get_robot_snapshot' and r.get('snapshot_id'):
            sid=r['snapshot_id']
            b=read(p/(sid+'.body.json'))['measurement']
            assert b['state_id']==sid
            views={}
            for cam in ('d415','d435'):
                h=hashlib.sha256((p/(sid+cam+'.png')).read_bytes()).hexdigest()
                k=next((t for t in delivered.get(h,[]) if t>i),None)
                views[cam]=dict(sha256=h,next_wire=k,generated=k is not None and turns[k]['status']=='received_model_reply')
            caps.append(dict(i=i,sid=sid,t=b['time_s'],views=views,
                             surfaces=[(v['uv'],v['rgb']) for v in read(p/(sid+'.surfaces.json'))['d415']]))
    history=read(p/'history.json')
    ops=read(p/'operations.json')
    totals=sum(t['usage']['total_tokens'] for t in turns if t['usage'])
    summary=dict(run=p.name,strict=layers['registered'],termination=events['termination'],sim_s=events['sim_s'],
            wall_s=events['wall_s'],known_tokens=totals,unknown_usage=sum(not t['usage'] for t in turns),
            requests=len(turns),calls=len(rows),errors=Counter(c['error'] for c in rows if c['error']),
            ops=Counter(o['status'] for o in ops),capture_times=sorted(set(round(c['t'],6) for c in caps)),
            recorded=(p/'stream.jsonl').exists(),missing_close_snapshot=sum(c['args'].get('gripper_command')=='close'
                and 'snapshot_id' not in c['args'] for c in rows))
    print(tag,summary)
    result=dict(summary=summary,turns=turns,calls=rows,captures=caps,physical=layers,
            fixture=(p/'fixture.jsonl').read_text() if (p/'fixture.jsonl').exists() else None,
            answer=history[-1]['content'] if history[-1]['role']=='assistant' else None)
    (out/(tag+'.json')).write_text(json.dumps(result,indent=2,ensure_ascii=False))
for tag in sys.argv[2]:audit(tag)
