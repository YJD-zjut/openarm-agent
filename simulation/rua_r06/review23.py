"""Independent R06 E02 and E03 reconstruction from published originals."""
from pathlib import Path
import sys,hashlib,io,json,tarfile
import numpy as np


def review(base,tag):
    root=base/tag
    pack=root/'raw.tar.xz'
    assert hashlib.sha256(pack.read_bytes()).hexdigest()=={'E02':'c16b663aa83798dffed16dc5ad9335059de9f41715039b4c4954d60294874123','E03':'e5448b6b437940e86f673d875a2cc7b948f00bd388eea77da557fe9d98d9dd8a'}[tag]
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
    assert ev['termination']=='stop' and len(ev['requests'])=={'E02':14,'E03':13}[tag]
    calls=[]
    tokens=0
    for i in range(len(ev['requests'])):
        req=read(f'{i}.request')
        resp=read(f'{i}.response')
        j=len(req['messages'])
        assert req['messages']==hist[:j] and hist[j]==resp['choices'][0]['message']
        assert resp['delivery']=='reply_received' and resp['usage']==ev['requests'][i]['usage']
        tokens+=resp['usage']['total_tokens']
        if i==len(ev['requests'])-1:
            assert not hist[j].get('tool_calls') and resp['choices'][0]['finish_reason']=='stop'
            continue
        for j2,c in enumerate(hist[j]['tool_calls'],1):
            r=ev['calls'][len(calls)]
            assert c['id']==hist[j+j2]['tool_call_id']==r['id']
            assert json.loads(hist[j+j2]['content'])==r['result'] and c['function']['name']==r['tool']
            calls.append(r['tool'])
    assert len(calls)==len(ev['calls'])
    if tag=='E03':
        refused=ev['calls'][3]['result']
        assert refused['error']=='stale_plan' and refused['dispatched'] is False
    for op,i in zip(read('operations'),[calls.index('execute_grasp_attempt'),calls.index('place_on_support')],strict=True):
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
    score=json.loads((root/'score.json').read_bytes())
    assert len(t)-n==score['excluded_passive'] and len(lift)==score['offtable_bilateral_samples']
    assert np.array_equal(x[-1],score['final'])
    assert np.array_equal(x[40],score['initial'])
    total=read('stages')[-1]['actual_tcp'][2][3]-withdraw['initial_tcp'][2][3]
    rise=x[lift,2].max()-x[40,2]
    distance=np.linalg.norm(x[-1,:2]-x[40,:2])
    assert np.allclose([final,rise,distance,total],
                       [score['support_without_fingers_s'],score['max_rise'],score['horizontal_change_m'],
                        score['withdraw_fk_delta'][2]],rtol=0,atol=1e-12)


    edges=None
    if tag=='E03':
        from PIL import Image
        from base64 import b64decode
        snap='d5b95fc9c3a645fbb572122f8babd0bd'
        frame=read(snap)['frames']['d435']
        rgb=lambda b:np.asarray(Image.open(io.BytesIO(b)).convert('RGB'))
        im=rgb(data[frame['revision']+'.png'])
        delivered=[]
        seen=0
        references=[]
        for i in range(len(ev['requests'])):
            req=read(f'{i}.request')
            if snap in json.dumps(req['messages']):references.append(i)
            for m in req['messages']:
                if type(m.get('content'))!=list:continue
                for item in m['content']:
                    if item['type']=='image_url':seen+=1
                    if item['type']=='image_url' and np.array_equal(im,rgb(b64decode(item['image_url']['url'].split(',')[1]))):
                        delivered.append(i)
        # Raw top row, no semantic segmentation or object identity inference.
        from collections import Counter
        top=Counter(map(tuple,im[0].tolist()))
        edges=dict(frame=frame['revision'],t=frame['sim_time'],received_zero_based=delivered,
                   id_only=references,images_compared=seen,top_rgb_counts=top.most_common(8),shape=im.shape)
    return dict(tag=tag,run=score['run'],members=len(data),requests=len(ev['requests']),calls=calls,tokens=tokens,
                rise_m=rise,xy_m=distance,withdraw_z=total,table_only_s=final,
                final_answer=hist[-1]['content'],independent_visual_check=edges)

if __name__=='__main__':
    print(json.dumps([review(Path(sys.argv[1]),tag) for tag in ('E02','E03')],ensure_ascii=False,indent=2))
