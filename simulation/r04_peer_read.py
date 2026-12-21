"""Read Monitor B01 compact package offline. No controller or inference imports."""
import base64, hashlib, io, json, sys
from pathlib import Path
import numpy as np
from PIL import Image


def check(root):
    manifest=(root/'list.tsv').read_text().splitlines()
    verified=0
    for line in manifest:
        digest,size,name=line.split('\t')
        f=root/'archive'/name
        if f.is_file():
            assert f.stat().st_size==int(size) and hashlib.sha256(f.read_bytes()).hexdigest()==digest
            verified+=1
    print('available/manifest',verified,len(manifest))
    assert verified
    seen=set()
    prompts={}
    frames={}
    tokens=0
    for j in range(11,20):
        tag=f'X{j}'
        p=root/'archive/runs'/(root/'reports'/(tag+'.run')).read_text().strip()
        read=lambda name: json.loads((p/(name+'.json')).read_bytes())
        rows=list(map(json.loads,(p/'activity.jsonl').read_bytes().splitlines()))
        assert all(a['ns']<=b['ns'] and a['sim_s']<=b['sim_s'] for a,b in zip(rows,rows[1:]))
        by={a['kind']:a for a in rows}
        ops=read('operations')
        assert len(ops)==2 and by['case']['tag']==tag
        stream=list(map(json.loads,(p/'stream.jsonl').read_bytes().splitlines()))
        diffs=[]
        for turn,key in enumerate(('pending_only','consume'),1):
            a=read(f'{turn}.proposal')
            assert a==by[key]['packet']
            reply=read(f'{turn}.response')
            assert reply['bridge_request_id']==a['bridge'] and a['bridge'] not in seen
            seen.add(a['bridge'])
            tokens+=reply['usage']['total_tokens']
            tool,=reply['choices'][0]['message']['tool_calls']
            assert tool['function']['name']=='shift_world' and tool['id']==a['call']['id']
            assert json.loads(tool['function']['arguments'])==dict(delta_m=a['call']['delta_m'])
            raw=(p/f'{turn}.request.json').read_bytes()
            assert hashlib.sha256(raw).hexdigest()==a['wire']
            req=json.loads(raw)
            images=req['messages'].pop()['content']
            assert req==prompts.setdefault(turn,req)
            refs=[r for r in stream if r['evidence'] in a['evidence']]
            assert [r['camera'] for r in refs]==['d415','d435'] and refs[0]['state_id']==refs[1]['state_id']
            for im,r in zip(images,refs,strict=True):
                rgb=np.asarray(Image.open(io.BytesIO(base64.b64decode(im['image_url']['url'].split(',')[1]))))
                index=(turn,None if turn==1 else by['case']['condition'],r['camera'])
                diffs.append(int(np.any(rgb!=frames.setdefault(index,rgb),axis=-1).sum()))
                assert r['captured_ns']<=r['published_ns']<=a['received_ns']<=a['start_ns']<=a['ready_ns']<=by[key]['ns']
        d11=json.loads((root/'reports/D11/controls.json').read_bytes())[j-11]
        assert diffs==d11['pre_changed_px']+d11['post_changed_px_in_condition']
        start,end=by['resolve'],by['receipt']
        assert by['pick_boundary']['ns']<=by['consume']['ns']<=start['ns']<=by['control_before_integration']['ns']<=by['encoder_change']['ns']<=end['ns']
        assert start['predecessor']==ops[0]['attempt_id'] and end['attempt']==ops[1]['attempt_id']
        assert start['command']==tool['id']==end['command']
        assert start['delta_m']==a['call']['delta_m']==ops[1]['intent']['translation_m']
        idx=read('layout')['block1']
        with np.load(p/'physics.npz') as f:
            k=[np.argmin(abs(f['time']-r['sim_s'])) for r in (start,end)]
            t=f['time'][k]
            dx=np.diff(f['qpos'][k,idx])[0]*1000
        print(tag,diffs,by['case']['mode'],by['pending_only']['packet']['call']['delta_m'][0],
              start['delta_m'][0],round((a['ready_ns']-by['pick_boundary']['ns'])*1e-6,2),
              round(start['sim_s']-by['pick_boundary']['sim_s'],4),round(dx,4),
              np.round((t-[start['sim_s'],end['sim_s']])*1000,3).tolist())
    print('unique requests/tokens',len(seen),tokens)


if __name__=='__main__':
    check(Path(sys.argv[1]))
