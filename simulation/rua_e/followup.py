"""Independent R03-E paired holds and exposure versus actual successor checks."""
import gzip
import json
import math
import sys
from pathlib import Path
from rua_e.check_peer import check,read

def lines(p):
    return list(map(json.loads,p.open()))

def held(r,t):
    return {(a-14)//2 for a,b,ok in r['fingers'] if str(b)==t and ok}=={0,1}

def lift(p,t):
    rows=list(map(json.loads,gzip.open(p/'a11.jsonl.gz')))
    initial=next(k for k,r in enumerate(rows) if r['terminal'])
    start=rows[initial]['objects']
    tail=rows[-126:]
    a=rows[-127]
    assert a['terminal'] and a['facts']['opposed_recent'] and held(a,t)
    o=a['objects'][t]
    dz=o['xyz'][2]-start[t]['xyz'][2]
    assert min(dz,o['clearance'])>abs(start[t]['clearance']) and not o['links']
    other='19' if t=='21' else '21'
    assert not held(a,other) and not any(held(x,other) and not x['objects'][other]['links'] for x in rows[initial:])
    co=0
    for r in reversed(rows[initial:-126]):
        if not held(r,t):
            break
        if (r['action']=='carry' and not r['objects'][t]['links'] and
            r['tcp'][2]<a['tcp'][2]-abs(start[t]['clearance']) and
            r['objects'][t]['xyz'][2]<o['xyz'][2]-abs(start[t]['clearance']) and
            math.dist(r['objects'][t]['rel'],o['rel'])<=.008):
            co+=1
    assert co
    for k,r in enumerate(tail):
        assert r['ctrl']==a['ctrl'] and abs(r['time']-a['time']-k*.002)<1e-8
        assert not r['error'] and not r['objects'][t]['links'] and held(r,t) and r['facts']['opposed_recent']
    slip=max(math.dist(x['objects'][t]['rel'],o['rel']) for x in tail)
    assert slip<=.008 and tail[-1]['terminal']
    return dict(target=t,dz_mm=1000*dz,clearance_mm=o['clearance']*1000,co_motion_samples=co,
                max_relative_shift_mm=slip*1000,hold_s=tail[-1]['time']-a['time'])

def correction(p):
    receipts={e['call_id']:e['result'] for e in lines(next(p.glob('?'*32+'.jsonl'))) if e['kind']=='receipt'}
    samples=set()
    out=[]
    for n in (7,8):
        call,=read(p/f'{n}.response')['choices'][0]['message']['tool_calls']
        assert call['function']['name']=='workspace' and json.loads(call['function']['arguments'])['key']=='pts'
        r=receipts[call['id']]
        assert not r['dispatched_executions']
        child=r['components']
        assert len(child)==(1 if n==7 else 7)
        for c in child:
            assert c['tool']=='surface_point' and c['execution'] is None
            pt=receipts[c['call_id']]
            q=pt['query']
            samples.add(q['snapshot_id'])
            if n==8:
                assert pt['world_m']==r['output']['result'][f"{q['x']}_{q['y']}"]
        if n==7:
            assert 'JSON scalar' in r['output']['error']
        assert any(m.get('tool_call_id')==call['id'] and json.loads(m['content'])==r
                   for m in read(p/f'{n+1}.wire.refs')['messages'])
        out.append(dict(turn=n,points=len(child),error=r['output'].get('error')))
    assert len(samples)==1
    return out

def view(p,ev,turn):
    import re,base64,io,hashlib
    import numpy as np
    from PIL import Image
    from scipy.ndimage import label,find_objects
    msg=read(p/f'{turn}.wire.refs')['messages'][-1]['content']
    def image(part):
        key=re.search(r'@R02PNG([0-9a-f]{64})@',part['image_url']['url'])[1]
        raw=(p.parent/(key+'.b64')).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==key
        return np.asarray(Image.open(io.BytesIO(base64.b64decode(raw))))
    if turn==3:
        sn=json.loads(msg[0]['text'])['snapshot']
        e,=[v for v in ev if v['kind']=='sample' and v['snapshot_id']==sn['snapshot_id']]
        assert e['state']['id']==sn['state_id'] and e['state']['eef']==sn['eef']
        for j in [1,3]:
            assert hashlib.sha256(image(msg[j+1]).tobytes()).hexdigest()==e['hashes'][msg[j]['text']]
    im=image(msg[-1])
    h,w,_=im.shape
    r,g,b=im.astype(float).transpose(2,0,1)
    lab,n=label((b>120)&(b>2*r)&(b>2*g))
    i=np.argmax(np.bincount(lab.ravel())[1:])+1
    y,x=find_objects(lab)[i-1]
    return dict(wrist_rgb_sha256=hashlib.sha256(im.tobytes()).hexdigest(),
                saturated_blue_pixels=int((lab==i).sum()),bbox_xyxy=[x.start,y.start,x.stop,y.stop],
                nearest_image_edge_px=min(x.start,y.start,w-x.stop,h-y.stop))


def moving(p):
    ticks=lines(p/'clock.jsonl')
    ev=lines(next(p.glob('?'*32+'.jsonl')))
    controls=lines(p/'control/audit.jsonl')
    inputs={x['step']:x for x in ticks if x['kind']=='input'}
    samples={x['step']:x for x in ticks if x['kind']=='sample'}
    links=[x for x in ev if x['kind']=='candidate_link']
    first=links[0]
    assert first['wire']==read(p/'files.json')['1.wire']
    meta=json.loads(read(p/'1.wire.refs')['messages'][-1]['content'][0]['text'])
    body=meta['at_capture']
    assert body['tcp_m']==samples[16]['eef'] and body['time_s']==samples[16]['sim']
    assert meta['jaw']==samples[16]['jaw'] and meta['current_at_decision']=='unknown'
    vel=[(x-y)/(samples[16]['sim']-samples[15]['sim']) for x,y in zip(samples[16]['eef'],samples[15]['eef'])]
    assert math.dist(vel,body['velocity_m_s'])<1e-10
    end=controls[4]['end']
    overlap=sum(1 for k,v in inputs.items() if k<=end and first['send_ns']<=v['ns']<=first['response_ns'])
    m=first['call']
    assert m[1]=='move'
    start=first['handoff_steps']
    cmd,=[c for c in controls if c['start']==start]
    dispatch,=[e for e in ev if e['kind']=='dispatch' and e['execution']==cmd['receipt']['execution']]
    assert dispatch['cmd']['xyz']==m[2]['xyz_m']
    assert first['first_boundary_ns']<first['ready_ns']<=dispatch['wall_ns']<=inputs[start+1]['ns']<=samples[start+1]['ns']
    assert cmd['receipt']['status']=='segment_finished'
    receipt,=[x for x in ev if x['kind']=='receipt' and x['call_id']==m[0]]
    assert receipt['result']['execution']==cmd['receipt']['execution']
    handoff,=[x for x in ev if x['kind']=='handoff' and x['turn']==1]
    assert receipt['result']['status']==handoff['status']=='motion_completed'
    assert handoff['steps']==cmd['end'] and samples[cmd['end']]['ns']<=receipt['wall_ns']<=handoff['wall_ns']
    assert any(x['kind']=='handoff' and x['turn']==2 and x['tool']=='observe' and x['status']=='read' for x in ev)
    assert links[1]['call'][1]=='observe'
    return dict(initial=view(p,ev,1),new=view(p,ev,3),sha=first['wire'],overlap=overlap,prefix_end=end,
        ready_after_boundary_s=(first['ready_ns']-first['first_boundary_ns'])/1e9,
        first_control=start+1,goal=dispatch['cmd']['xyz'],endpoint_error_mm=1000*math.dist(
            samples[cmd['end']]['eef'],dispatch['cmd']['xyz']),capture_body=body)

if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    root=Path(sys.argv[1])
    summary={}
    for t in ['ES06','ES07','ES08-D1','ES08-D2']:
        p=root/'r03c_data'/t
        r=check(root,t,{})
        row=summary[t]={k:r[k] for k in ('steps','verified','unavailable','requests','first')}
        if t.startswith('ES08'):
            row['moving']=moving(p)
        else:
            row['lift']=lift(p,r['target'])
            if t=='ES07':
                row['recovery']=correction(p)
    assert summary['ES08-D1']['moving']['sha']==summary['ES08-D2']['moving']['sha']
    print(json.dumps(summary,indent=2))
