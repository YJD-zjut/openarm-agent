"""Join actual delivery and wall clocks, not nominal tick or implied model access."""
import base64,io,json,sys,hashlib
import numpy as np
from PIL import Image
from r04b_live_score import score,root,rows
from r04b_live import CASES,FEEDBACK

def digest(tag):
    r=score(tag)
    d=root/tag
    clocks=rows(d/'clock.jsonl')
    inputs=[e for e in clocks if e['kind']=='input']
    samples={e['step']:e for e in clocks if e['kind']=='sample'}
    request=[]
    for n,q in enumerate(r['requests'],1):
        wire=json.loads((d/f'{n}.wire.refs').read_bytes())
        msg=wire['messages'][-1]['content']
        raw=[]
        for part in msg:
            if part['type']!='image_url':continue
            key=part['image_url']['url'].split(',')[1]
            value=(root/(key[7:-1]+'.b64')).read_bytes()
            assert hashlib.sha256(value).hexdigest()==key[7:-1]
            raw.append(np.asarray(Image.open(io.BytesIO(base64.b64decode(value,validate=True)))))
        assert len(raw)==2 and all(im.shape==(384,384,3) for im in raw)
        for e in r['observations']:
            if e['kind']=='watch_sample' and e['step']==q['step']:
                assert e['image_sha256']==hashlib.sha256(raw[0].tobytes()).hexdigest()
        text=json.loads((d/f'{n}.response').read_bytes())['choices'][0]['message'].get('content')
        req=dict(step=q['step'],signal_center_rgb=raw[0][219,146].tolist(),call=q['call'],text=text,
                 inputs_during_request=sum(q['sent']<=x['ns']<=q['ready'] for x in inputs))
        if 'start' in r and q['step']==r['start']+2:
            assert q['capture'] and q['capture']<=samples[q['step']]['ns']
            req['ms_relative_to_motion_end']={k:(q[k]-r['return_ns'])/1e6 for k in ['capture','sent','ready']}
        request.append(req)
    audit=rows(d/'control/audit.jsonl')
    delivery=[]
    for n,q in enumerate(request,1):
        w=json.loads((d/f'{n}.wire.refs').read_bytes())
        system=w['messages'][0]['content']
        if 'first_motion_status' not in system:continue
        ctx=json.loads(system.split('cancel or revise. ',1)[1])
        assert n>1 and request[n-2]['call'][1]=='observe'
        assert ctx['first_return_step']==r['end'] and q['step']>=r['end']
        assert ctx['observe_calls_since_return']==len(delivery)+1
        assert 'total_offset_from_lift_m' in w['tools'][0]['function']['parameters']['required']
        delivery.append(dict(turn=n,context=ctx))
    lag=[(x['ns']-x['due_ns'])/1e6 for x in inputs]
    extra=dict(feedback=delivery,post_first_segments=[[e['start'],e['end']] for e in audit if 'end' in r and e['start']>=r['end']]) if tag in FEEDBACK else {}
    return dict(tag=tag,**extra,condition=(CASES|FEEDBACK).get(tag),calls=request,meta=r['meta'],late_input_ms=max(lag),
        terminal=r['terminal'],consumed=r['consumption'],start=r.get('start'),end=r.get('end'),
        brake=r.get('brake_step'),first=r.get('first_mm'),total=r.get('total_mm'),
        tail=r.get('tail_mm_s'),held_boundaries=r.get('opposed_air_all_boundaries'))

if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps([digest(t) for t in sys.argv[1:]],indent=1))
