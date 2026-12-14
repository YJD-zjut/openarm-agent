from vision18b import *
dst=R/'held18b';dst.mkdir()
jobs=list(itertools.product([15,28,41],['butter','chocolate pudding','tomato sauce'],'GH'))
random.Random(1803).shuffle(jobs)
for k,(i,q,m) in enumerate(jobs):
    p=folder(i)
    snap=next(c['result']['snapshot_id'] for c in read(p/'events.json')['calls'] if c['tool']=='get_robot_snapshot' and c['result']['steps']>10)
    img=(p/(snap+dict(G='agentview',H='robot0_eye_in_hand')[m]+'.png')).read_bytes()
    msg=[dict(type='text',text=f'Is the gripper holding {q}? Answer exactly yes, no, or unknown if uncertain.'),dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode(img).decode()))]
    req=dict(model='qwen4',temperature=0,reasoning_effort='none',max_tokens=32,messages=[dict(role='user',content=msg)])
    (dst/f'{k}.request.json').write_text(json.dumps(req))
    st=time.monotonic();out=local(req);sec=time.monotonic()-st
    (dst/f'{k}.response.json').write_text(json.dumps(out))
    with (dst/'index.jsonl').open('a') as f:print(json.dumps(dict(k=k,i=i,j=i,q=q,m=m,sec=sec)),file=f)
