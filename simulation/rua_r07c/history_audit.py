"""After exit only. Check sensor packets vs actual accepted main requests."""
import base64,json,sys,io
from pathlib import Path
from hashlib import sha256
from PIL import Image
import numpy as np
from rua_r06.reconcile import lines
from rua_r07m.panda import signal,sha
from rua_r07cm.gallery import sheet


def audit(root):
    events=lines(next(root.glob('?'*32+'.jsonl')))
    assert events[-1]['kind']=='end'
    clock=lines(root/'clock.jsonl')
    samples=lines(root/'evaluation/a11.jsonl')
    changes=[x for x in clock if x['kind'].startswith('renderer_')]
    sources={}
    for p in clock:
        if p['kind']!='publish':continue
        step=p['step']
        raw=(root/f'r05-frame-{step}.npz').read_bytes()
        with np.load(io.BytesIO(raw),allow_pickle=False) as f:
            assert int(f['step'])==step and f['time']==p['sim']
            row=min(samples,key=lambda r:abs(r['time']-p['sim']))
            assert abs(row['time']-p['sim'])<1e-7
            check=signal(f,row['objects']['21']['xyz'])
            sources[step]=dict(evidence='sha256:'+sha(raw),rgb=check['median_rgb'],
                depth_compatible=check['within_sphere_n'],published=p['ns'],
                camera_hashes=[sha(f[c].tobytes()) for c in ['agentview','robot0_eye_in_hand']],
                exact_history=[],automatic=[],gallery=[])
    grids={}
    for e in events:
        if e['kind']!='gallery_prepared':continue
        g=e['grid']
        for s in e['sources']:
            assert sources[s['key']]['evidence']==s['evidence']
            assert sources[s['key']]['published']<=e['ready_ns']
        # Archived monotonic values belong to the source boot. Replay only
        # exact verified packets, including unknown sessions, without actuation.
        req,=[r for r in events if r['kind']=='sensor_request' and r['call_id']==e['call_id']]
        labels=req['args'].get('step_labels',False)
        assert type(labels) is bool
        def load(k):
            raw=(root/f'r05-frame-{k}.npz').read_bytes()
            assert 'sha256:'+sha(raw)==sources[k]['evidence']
            with np.load(io.BytesIO(raw),allow_pickle=False) as z:
                assert int(z['step'])==k and 0<int(z['capture_ns'])<=sources[k]['published']<=e['ready_ns']
                return z[e['camera']],{}
        grid,src,png=sheet(g['steps'],load,native=True,labels=labels)
        assert grid==g and [p['tile_sha256'] for p in src]==[p['tile_sha256'] for p in e['sources']]
        grids[g['image_sha256']]=g['steps']
    turns=[]
    for e in events:
        if e['kind']!='preflight':continue
        t=e['turn']
        raw=(root/f'{t}.wire').read_bytes()
        assert sha(raw)==e['wire'] and any(v['kind']=='delivery' and v['wire']==e['wire'] and v['accepted_response'] for v in events)
        for m in json.loads(raw)['messages']:
            parts=m.get('content')
            if m['role']!='user' or not isinstance(parts,list) or not parts:continue
            title=parts[0].get('text','')
            if not title.startswith('Historical'):continue
            imgs=[base64.b64decode(k['image_url']['url'].split(',')[1],validate=True) for k in parts if k['type']=='image_url']
            if not imgs:continue
            if ' thumbnails,' in title:
                g,=imgs
                steps=grids[sha(g)]
                key='gallery'
            elif title.startswith(('Historical only. Sensor capture','Historical dual image during')):
                h=[sha(np.asarray(Image.open(io.BytesIO(b))).tobytes()) for b in imgs]
                steps=[n for n,r in sources.items() if r['camera_hashes']==h and r['published']<=e['wall_ns']]
                assert steps
                if len(steps)>1:
                    steps=[n for n in steps if sources[n]['evidence'] in title]
                    if not steps:continue  # ambiguous exact frame, no ownership claim
                key='exact_history' if title.startswith('Historical only.') else 'automatic'
            else:continue
            for n in steps:
                assert sources[n]['published']<=e['wall_ns']
                sources[n][key].append(t)
        msg=json.loads((root/f'{t}.response').read_bytes())['choices'][0]['message']
        calls=[c['function'] for c in msg.get('tool_calls') or []]
        turns.append(dict(turn=t,statement=msg.get('content'),calls=calls))
    return dict(run=root.name,end=events[-1],changes=changes,sources=sources,turns=turns,
                queries=[e for e in events if e['kind'] in ('sensor_request','sensor_result','gallery_prepared')],
                scope='Recorded exposures and received requests. No inference of adoption. Centre sample conditional on projection; occlusion possible.')

if __name__=='__main__':
    assert __debug__
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
