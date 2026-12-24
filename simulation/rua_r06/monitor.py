"""Independent R06 E01 and STREAM1 reconstruction from published originals."""
from pathlib import Path
import sys,hashlib,io,json,tarfile
import numpy as np


def review(base):
    root=base/'E01'
    pack=root/'raw.tar.xz'
    assert hashlib.sha256(pack.read_bytes()).hexdigest()=='7db30a660298c7d5c2ae3f337632018fedf26a1e7760fe3a00070657a9b02b12'
    index={k:(h,int(n)) for h,n,k in (l.split('\t') for l in (root/'index.tsv').read_text().splitlines())}
    data={}
    with tarfile.open(pack) as t:
        for m in t:
            if not m.isfile():continue
            k=Path(m.name).name
            b=t.extractfile(m).read()
            assert k not in data and index[k]==(hashlib.sha256(b).hexdigest(),len(b))
            data[k]=b
    read=lambda k:json.loads(data[k+'.json'])
    ev=read('events')
    hist=read('history')
    assert ev['termination']=='stop' and len(ev['requests'])==15
    calls=[]
    tokens=0
    for i in range(15):
        req=read(f'{i}.request')
        resp=read(f'{i}.response')
        j=len(req['messages'])
        assert req['messages']==hist[:j] and hist[j]==resp['choices'][0]['message']
        assert resp['delivery']=='reply_received' and resp['usage']==ev['requests'][i]['usage']
        tokens+=resp['usage']['total_tokens']
        if i==14:
            assert not hist[j].get('tool_calls') and resp['choices'][0]['finish_reason']=='stop'
            continue
        c,=hist[j]['tool_calls']
        r=ev['calls'][i]
        assert c['id']==hist[j+1]['tool_call_id']==r['id']
        assert json.loads(hist[j+1]['content'])==r['result'] and c['function']['name']==r['tool']
        calls.append(json.loads(c['function']['arguments']))
    assert not any(c['tool']=='placement_probes' for c in ev['calls'])
    q1,q2,cmd=calls[9:12]
    assert q1['snapshot_id']==q2['snapshot_id'] and cmd==dict(q2,after_operation=1)
    assert q1!=q2
    for i in (9,10):
        r=ev['calls'][i]['result']
        assert not r['executed'] and not r['dispatch_authorization'] and r['operation_number']==1
        assert r['nominal_route_found']==(i==10) and r['snapshot_id']==q2['snapshot_id']
    for op,i in zip(read('operations'),[7,11],strict=True):
        r=ev['calls'][i]['result']
        assert op['attempt_id']==r['attempt_id'] and op['status']==r['status']=='completed'
    with np.load(io.BytesIO(data['physics.npz']),allow_pickle=False) as d:
        t=d['time']
        assert np.all(np.diff(t)>0)
        n=int(np.searchsorted(t,ev['sim_s'],side='right'))
        a=read('layout')['block0']
        x=d['qpos'][:n,a:a+3]
    peers=[{v for pair in row if 'block0' in pair for v in pair if v!='block0'} for row in read('contacts')[:n]]
    pads={'openarm_right_'+s+'_finger_collision' for s in ('left','right')}
    lift=[i for i,p in enumerate(peers) if pads<=p and 'front_table' not in p]
    settled=1+max(i for i,p in enumerate(peers) if p!={'front_table'})
    final=t[n-1]-t[settled]
    withdraw=next(s for s in read('stages') if s['label']=='withdraw_vertical' and 'actual_tcp' in s)
    dz=withdraw['actual_tcp'][2][3]-withdraw['initial_tcp'][2][3]
    score=json.loads((root/'M05-R06SCORE1-audit.json').read_bytes())
    assert len(t)-n==score['excluded_passive'] and len(lift)==score['offtable_bilateral_samples']
    assert np.array_equal(x[-1],score['final'])
    assert np.array_equal(x[40],score['initial'])
    total=read('stages')[-1]['actual_tcp'][2][3]-withdraw['initial_tcp'][2][3]
    rise=x[lift,2].max()-x[40,2]
    distance=np.linalg.norm(x[-1,:2]-x[40,:2])
    assert np.allclose([final,rise,distance,total],
                       [score['support_without_fingers_s'],score['max_rise'],score['horizontal_change_m'],
                        score['withdraw_fk_delta'][2]],rtol=0,atol=1e-12)

    stream=base/'STREAM1'
    obs=json.loads((stream/'receipts.json').read_bytes())
    published=list(map(json.loads,(stream/'stream.jsonl').read_bytes().splitlines()))
    inside=[]
    for src,row in zip(published,obs['rows'],strict=True):
        assert all(src[k]==row[k] for k in ('run','reference','revision','camera','file','evidence','state_id','published_ns'))
        assert src['captured_ns']==row['capture_ns']<=src['sensor_ready_ns']<=row['published_ns']<=row['received_ns']<=row['ready_ns']
        if obs['start_ns']<=row['capture_ns']<=row['ready_ns']<=obs['end_ns']:inside.append(row['revision'])
    return dict(run=score['run'],verified=len(data),missing=sorted(index.keys()-data.keys()),tokens=tokens,
                decisions=[q1,q2,cmd],n_lift=len(lift),final=x[-1].tolist(),table_only_s=final,
                rise=rise,horizontal=distance,withdraw_vertical_dz=dz,withdraw_total_dz=total,stream_revisions_inside=inside)
if __name__=='__main__':print(json.dumps(review(Path(sys.argv[1])),indent=2))
