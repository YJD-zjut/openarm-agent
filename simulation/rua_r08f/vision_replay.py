"""F276. Recount sealed API inputs only. No actuator, retries or inference."""
import base64
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace as Bag
import numpy as np
from PIL import Image

from . import reference_tests as upstream
from .desktop import adapt,hashes
from .gap_audit import records
from .vision_window import VisionWindow,public_reader


def from_archive(root,get):
    # Rebuild only the snapshot lookup that review_snapshot actually reads.
    sim=Bag(run=root,snap=None,cameras_by_id={},
            memory=Bag(body=lambda sid:json.loads(get(sid+'.body.json'))))
    recall=public_reader(sim)
    def read(kind,key,name):
        if kind=='feedback':
            for end in ('source.json',name+'.png',name+'.npz'):
                get('feedback/'+key+'/'+end)
            pixels=get('feedback/'+key+'/'+name+'.png')
        else:
            raw=json.loads(get(key+'.json'))
            view=raw['frames'][name]
            assert view['camera_name']==name and raw['snapshot_id']==key
            pixels=get(view['revision']+'.png')
            ident=Bag(source='archived PNG',snapshot_id=key,state_id=key,frame='base',
                      time_s=view['sim_time'],camera=name)
            sim.cameras_by_id[key,name]=Bag(identity=ident,rgb=np.asarray(Image.open(BytesIO(pixels))))
        url=recall(kind,key,name)
        assert base64.b64decode(url.split(',',1)[1],validate=True)==pixels
        return url
    return read


def replay(tag):
    h,p,get=records(tag)
    folder=Path(__file__).parent/('OF'+tag)
    manifest={name:key for key,name in (s.split('  ',1)
              for s in (folder/'originals.sha256').read_text().splitlines())}
    hist=json.loads(get('history.json'))
    refs={}
    for m in hist:
        if m['role']!='tool':continue
        v=json.loads(m['content'])
        refs[m['tool_call_id']]=v
        for c in v.get('components',[]):refs[c['id']]=c['result']
    read=from_archive(p,get)
    assert h['binding']['history']=='receipts'
    window=VisionWindow()
    rows=[]
    for i in range(len(list(p.glob('*.request.json')))):
        log=Path('runs/r08-jobs')/h['job']/'requests'/f'{i}.log'
        assert sha256(log.read_bytes()).hexdigest()==manifest[str(log)]
        before=json.loads(log.read_bytes())
        raw=get(f'{i}.request.json')
        q=json.loads(raw)
        msgs=q['messages']
        assert hashes(msgs)==before['image_sha']
        # Do not provide future receipts to the adapter, even for an old key.
        keys={m['tool_call_id'] for m in msgs if m['role']=='tool'}
        active={k:refs[k] for k in keys}
        active.update({v['id']:refs[v['id']] for k in keys for v in refs[k].get('components',[])})
        out,detail=window.apply(msgs,active,read)
        changed=[j for j,(u,v) in enumerate(zip(msgs,out,strict=True)) if u!=v]
        assert len(changed)==len(detail['groups'])
        for j in changed:
            assert (msgs[j]['role']==out[j]['role']=='user' and type(msgs[j]['content']) is list
                    and out[j]['content'].startswith('Archived D415/D435 RGB'))
        assert out[-1]==msgs[-1] and q==json.loads(raw)
        # Unchanged accepted requests retain the recorded engine count.
        if changed or not before['submitted']:
            wire,a=adapt(dict(q,messages=out))
            expected=a['expected']
            assert a['image_sha']==hashes(out)
            assert bool(wire)==(expected<32760)
        else:
            assert before['expected']==before['usage']['prompt_tokens']
            expected=before['expected']
        rows.append(dict(turn=i,old=before['expected'],new=expected,
            old_images=detail['before'],new_images=detail['after'],
            original_sent=before['submitted'],fits=expected<32760,
            replaced=changed,verified_now=[g for g in detail['groups'] if g['new']]))
        window.prompt=expected
    return dict(job=h['job'],run=p.name,requests=rows,
                changed=sum(bool(x['replaced']) for x in rows),
                extra_room=sum(x['old']-x['new'] for x in rows))


if __name__=='__main__':
    assert __debug__
    ref=Path(sys.argv[1])
    original=ref/'PyRUA-Lean/src/pyrualean/skydive/kv_window.py'
    assert original.read_bytes()==Path(__file__).with_name('upstream').joinpath('kv_window.py').read_bytes()
    upstream.TESTS['PyRUA-Lean']=['test_skydive_duplex.py','-k','hysteresis_vision_window']
    tests=upstream.run(ref,'PyRUA-Lean')
    assert not tests['exit'] and len(tests['outcomes'])==2
    print(json.dumps(dict(original_tests=tests,comparisons=[replay(t) for t in ('271','240')],
        scope='Frozen local tokenizer comparisons. No model output, measured cache gain, or motion.'),indent=1))
