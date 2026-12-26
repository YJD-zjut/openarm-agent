"""Post hoc pixel transitions and timing. Never an online condition or success criterion."""
import json,io,base64,sys
import numpy as np
from pathlib import Path
from hashlib import sha256
from PIL import Image
from rua_r06.reconcile import lines,check


def images(w):
    for m in w['messages']:
        if type(m['content'])!=list:continue
        for x in m['content']:
            if x['type']!='image_url':continue
            b=base64.b64decode(x['image_url']['url'].split(',')[1],validate=True)
            yield np.array(Image.open(io.BytesIO(b)).convert('RGB'),dtype=np.int16)


def trace(root):
    ledger=lines(next(root.glob('?'*32+'.jsonl')))
    clk=lines(root/'clock.jsonl')
    read=json.loads((root/'r06-opinion/candidate-1.json').read_bytes())
    start,=[e for e in ledger if e['kind']=='watch_start']
    if start['mode']=='early-pull':
        review=json.loads((root/'r06-opinion/background.json').read_bytes())
        watch=dict(review,wall_ns=review['ready_ns'])
    else:
        watch,=[e for e in ledger if e['kind']=='watch_result']
    state,=[e for e in ledger if e['kind']=='receipt' and e['call_id']==watch['call_id']]
    execution=state['result']['execution']
    pace,=[i for i,e in enumerate(clk) if e.get('execution')==execution and e['kind']=='pacing_boundary']
    segment=clk[pace+1:next((i for i,e in enumerate(clk) if i>pace and e['kind']=='pacing_boundary'),len(clk))]
    target,=[c for c in segment if c['kind']=='publish' and c['step']==watch['step']]
    end=max(c['ns'] for c in segment if c['kind']=='sample')
    last_input=max(c['ns'] for c in segment if c['kind']=='input')
    check(target['ns']<=read['send_ns']<=read['ready_ns'],'clock')
    first=next(images(json.loads((root/'1.wire').read_bytes())))
    # Describe the initially most blue connected component without task truth.
    from scipy.ndimage import label
    r,g,b=first.transpose(2,0,1)
    a,n=label((b>r)&(b>g))
    if not n:raise ValueError('no blue reference')
    mask=a==np.bincount(a.ravel())[1:].argmax()+1
    def compare(im):
        rgb=im[mask]
        return dict(pixel_hash=sha256(im.astype('uint8').tobytes()).hexdigest(),
                    mean_rgb=rgb.mean(axis=0).tolist(),red_dominant=int((rgb[:,0]>rgb[:,2]).sum()))
    side=next(images(json.loads((root/'r06-opinion/1.wire').read_bytes())))
    observed=[]
    for e in ledger:
        if e['kind']!='preflight':continue
        w=json.loads((root/f"{e['turn']}.wire").read_bytes())
        snap=None
        for m in w['messages']:
            if m['role']=='tool':
                tool=json.loads(m['content'])
                if isinstance(tool,dict) and tool.get('snapshot_id') and 'body' in tool:
                    snap=tool['snapshot_id']
            elif m['role']=='user' and snap and isinstance(m['content'],list) and snap in str(m['content'][0]):
                im=next(images(dict(messages=[m])),None)
                if im is not None and snap not in [o['snapshot'] for o in observed]:
                    observed.append(dict(first_wire=e['turn'],before_review=e['wall_ns']<watch['wall_ns'],snapshot=snap,**compare(im)))
                snap=None
    return dict(run=root.name,sample=watch['step'],send_vs_final_input_ms=(read['send_ns']-last_input)/1e6,
                ready_vs_final_sample_ms=(read['ready_ns']-end)/1e6,reference_size=int(mask.sum()),
                first=compare(first),side=compare(side),main_snapshot_pairs=observed,
                scope='Initial pixel coordinates only. Occlusion, motion, object identity and causal use not established.')


if __name__=='__main__':print(json.dumps(trace(Path(sys.argv[1])),indent=2))
