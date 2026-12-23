"""R05 independent placement and release audit. Read original records only."""
import base64, hashlib, io, json, math, os
from collections import Counter
from itertools import groupby
from pathlib import Path
import numpy as np
from PIL import Image

sha=lambda b:hashlib.sha256(b).hexdigest()
src=Path(os.environ['OPENARM_SIM_ROOT'])/'R05M-sources'
d=src/'I01-S3031'
out={}
runs={}
for sub in ('S030','S031','D162-164'):
    root=d/sub
    archive=sha((root/'subset.tar.xz').read_bytes())
    assert archive==(root/'subset.sha256').read_text().split()[0]
    manifest=(root/'originals.sha256').read_text().splitlines()
    count=0
    for line in manifest:
        h,name=line.split(None,1)
        p=root/name
        if p.is_file():
            assert sha(p.read_bytes())==h,name
            count+=1
    out[sub]=dict(archive=archive,matched=count,manifest=len(manifest))
    for p in root.glob('?'*32):
        if p.is_dir():
            key=sub if sub.startswith('S') else {'70ab':'D162','462d':'D163','1101':'D164'}[p.name[:4]]
            runs[key]=p
            assert count>0
runs['S029']=next((src/'I01-S029RAW1/raw').glob('82*'))
def lines(p):
    return [json.loads(b) for b in p.read_bytes().splitlines()]
def segments(p):
    units=lines(p/'control/audit.jsonl')
    samples=lines(p/'evaluation/a11.jsonl')
    start=0
    for u in units:
        rec=u['receipt']
        assert u['start']==start and u['end']==start+rec['steps']
        start=u['end']
        assert u['scans']==25*rec['steps']
        a=samples[:1+u['scans']]
        del samples[:len(a)]
        assert all(x['key'][0]==rec['execution'] for x in a)
        assert a[-1]['terminal'] and not any(x['terminal'] for x in a[:-1])
        assert all(x['index']==[i//25+1,i%25+1] for i,x in enumerate(a[:-1]))
        u['a']=a
    assert not samples
    return units

def table(x,b):
    return 1 in x['objects'][str(b)]['links']
def fingers(x,b):
    return {f[0] for f in x['fingers'] if f[1]==b}
def free(x,b):
    return table(x,b) and not fingers(x,b)
def xyz(x,b):
    return x['objects'][str(b)]['xyz']
def window(units,b):
    origin=units[0]['a'][-1]
    rows=[x for u in units[1:] for x in u['a'][:-1]]
    final=units[-1]['a'][-1]
    held=[x for x in rows if not x['objects'][str(b)]['links'] and
          {f[0] for f in x['fingers'] if f[1]==b and f[2]}>={15,17}]
    high=next(x for x in held if xyz(x,b)[2]-xyz(origin,b)[2]>.03)
    last=next((i for i,x in enumerate(reversed(rows)) if not free(x,b)),len(rows))
    tail=units[-1]['a']
    return dict(body=b,start=units[0]['end'],end=units[-1]['end'],
        lift_mm=1000*(max(xyz(x,b)[2] for x in held)-xyz(origin,b)[2]),
        y_after_lift_mm=1000*(xyz(final,b)[1]-xyz(high,b)[1]),
        y_total_mm=1000*(xyz(final,b)[1]-xyz(origin,b)[1]),
        clean_tail_ms=2*last,terminal_table_no_finger=free(final,b),
        final_segment_tcp_mm=1000*math.dist(tail[0]['tcp'],final['tcp']),
        final_segment_fingers=any(x['fingers'] for x in tail),
        other_max_mm=1000*max(math.dist(xyz(x,40-b),xyz(origin,40-b)) for x in rows))
def release(u):
    a=u['a'][:-1]
    def state(x):
        return ('table' if table(x,21) else 'off')+str(len(fingers(x,21)))
    return dict(cmd=u['cmd'],receipt=u['receipt'],max_clearance_mm=1000*max(x['objects']['21']['clearance'] for x in a),
                timeline_ms=[(s,2*len(list(g))) for s,g in groupby(a,state)],
                terminal=state(u['a'][-1]),errors=[x['index'] for x in a if x['error']])
def audit(s,n,split):
    p=runs[s]
    u=segments(p)
    ev=lines(next(p.glob('?'*32+'.jsonl')))
    follow,=[e for e in ev if e['kind']=='research_followup']
    answers=[e for e in ev if e['kind']=='answer']
    dispatch=[e for e in ev if e['kind']=='dispatch']
    assert [(x['execution'],x['cmd']) for x in dispatch]==[(v['receipt']['execution'],v['cmd']) for v in u[1:]]
    assert sum(e['wall_ns']<follow['wall_ns'] for e in dispatch)==split
    assert [e['turn'] for e in answers]==[follow['after_turn'],n]
    pre=[i for i,e in enumerate(ev) if e['kind']=='preflight']+[len(ev)]
    assert len(pre)==n+1
    history=[]; marks=[]; usage=Counter(); opens=[]; exchanges=[]
    for turn in range(1,n+1):
        wb=(p/f'{turn}.wire').read_bytes()
        rb=(p/f'{turn}.response').read_bytes()
        w=json.loads(wb); r=json.loads(rb)
        block=ev[pre[turn-1]:pre[turn]]
        ack,=[e for e in block if e['kind']=='delivery' and e['wire']==sha(wb)]
        assert ack['accepted_response'] is True and block[0]['wire']==sha(wb)
        z=r['usage']
        assert z['prompt_tokens']==block[0]['expected'] and z['total_tokens']==z['prompt_tokens']+z['completion_tokens']
        usage.update({k:z[k] for k in ('prompt_tokens','completion_tokens','total_tokens')})
        ms=w['messages']
        header=json.JSONDecoder().raw_decode(ms[1]['content'].split(': ',1)[1])[0]
        if turn==1:first=header
        if turn<=follow['after_turn']:assert header==first
        else:assert header==dict(event_id=follow['id'],task=follow['task'])
        if turn==follow['after_turn']+1:idx=len(history)+1
        history.extend(ms if turn==1 else ms[max(j for j,m in enumerate(ms) if m['role']=='assistant'):])
        if turn>follow['after_turn']:
            assert history[idx]['content']==follow['task']
            if f'Active goal received at original message index {idx}.' in ms[2]['content']:marks.append(turn)
        msg=r['choices'][0]['message']
        for a in answers:
            if turn==a['turn']:
                assert msg['content']==a['text'] and not msg.get('tool_calls')
        for call in msg.get('tool_calls') or []:
            f=call['function']
            if f['name']=='gripper' and json.loads(f['arguments']).get('command')=='open':
                opens.append([turn,json.loads(f['arguments'])])
        exchanges.append([turn,sha(wb),sha(rb)])
    assert ev[-1]['kind']=='end'
    out[s].update(run=p.name,usage=dict(usage),first=first,follow=follow,index=idx,marks=marks,
                  exchanges=exchanges,answers=answers,opens=opens,end=ev[-1],
                  windows=[window(u[:split+1],19),window(u[split:],21)],steps=u[-1]['end'],
                  scans=sum(x['scans'] for x in u))
    if s=='S030':
        pics=[part for m in ms if isinstance(m.get('content'),list)
              and any(t.get('text','').startswith('Historical only. Sensor capture') for t in m['content'])
              for part in m['content'] if part['type']=='image_url']
        assert len(pics)==2
        with np.load(p/'r05-frame-305.npz',allow_pickle=False) as z:
            for pic,k in zip(pics,['agentview','robot0_eye_in_hand']):
                with Image.open(io.BytesIO(base64.b64decode(pic['image_url']['url'].split(',')[1]))) as im:
                    assert np.array_equal(np.asarray(im),z[k])
        out[s]['matched_step']=305
    return u
old=audit('S030',67,9)
new=audit('S031',54,9)
assert out['S030']['first']['task']==out['S031']['first']['task']
assert out['S030']['follow']['task']==out['S031']['follow']['task']
out['release']={'S030':release(old[-1]),'S031':release(new[-2])}
for tag in ('D162','D163','D164'):
    ref='S029' if tag=='D164' else 'S030'
    units=segments(runs[tag])
    orig=segments(runs[ref]) if ref=='S029' else old
    n=units[-1]['start']
    assert n==(277 if ref=='S029' else 301)
    assert [(x['cmd'],x['end'],x['receipt']['status']) for x in units[:-1]]==[(x['cmd'],x['end'],x['receipt']['status']) for x in orig[:len(units)-1]]
    trace=lambda k:(runs[k]/'evaluation/trace.jsonl').read_bytes().splitlines()[:n]
    assert len(trace(ref))==n and trace(ref)==trace(tag)
    out['release'][tag]=release(units[-1])
    if ref=='S029':out['release'][ref]=release(orig[len(units)-1])
    if tag=='D162':prefix=units[-1]['a'][:-1]
    if tag=='D163':
        assert len(prefix)==150
        for x,y in zip(prefix,units[-1]['a']):
            assert all(x[k]==y[k] for k in ('time','tcp','fingers','objects','pairs'))
Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2))
print('verified two original sessions and three matched release prefixes')
