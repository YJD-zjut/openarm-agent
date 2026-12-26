"""Independent read-only E06. Compare both delivered cameras and actual grip contacts."""
from pathlib import Path
import base64, io, json, os
from hashlib import sha256
import numpy as np
from PIL import Image
from scipy.ndimage import label

out=Path(os.environ['R04_OUTPUT'])
def items(p):
    with p.open('rb') as f:
        for x in f:yield json.loads(x)
def images(wire):
    for m in wire['messages']:
        if isinstance(m['content'],list):
            for a in m['content']:
                if a['type']=='image_url':
                    raw=base64.b64decode(a['image_url']['url'].split(',')[1],validate=True)
                    yield np.asarray(Image.open(io.BytesIO(raw)).convert('RGB')).astype(int)
def check(tag, pack=None, *, unknown=False):
    src=out.parents[1]/'R05M-sources'/tag
    side=src/'r06-opinion'
    q=json.loads((side/'candidate-1.json').read_bytes())
    snap=q['source']
    p=out.parent/(pack or ('I01-R06PACK56' if tag=='R06S005' else 'I01-R06PACK34'))/tag/snap['run']
    req=(side/'1.wire').read_bytes()
    ans=(side/'1.response').read_bytes()
    assert sha256(req).hexdigest()==q['wire'] and sha256(ans).hexdigest()==q['response_sha']
    response=json.loads(ans)
    opinion=response['choices'][0]['message']['content']
    assert response['usage']['total_tokens']==q['spent']
    f=src/('r05-frame-%d.npz'%snap['step'])
    assert snap['evidence']=='sha256:'+sha256(f.read_bytes()).hexdigest()
    scene,wrist=images(json.loads(req))
    with np.load(f,allow_pickle=False) as a:
        np.testing.assert_array_equal(scene,a['agentview'])
        np.testing.assert_array_equal(wrist,a['robot0_eye_in_hand'])
    before=next(images(json.loads((p/'1.wire').read_bytes())))
    def dominant(rgb,i):
        return rgb[:,:,i]>np.max(np.delete(rgb,i,axis=2),axis=2)+40
    regions,_=label(dominant(before,2))
    counts=np.bincount(regions.ravel())[1:]
    blue=regions==(counts.argmax()+1)
    red=blue & dominant(scene,0)
    events=list(items(next(p.glob('?'*32+'.jsonl'))))
    entries=[x for x in events if x['kind']=='preflight']
    total=0
    presented=[]
    for i,e in enumerate(entries,1):
        b=(p/f'{i}.wire').read_bytes()
        assert e['turn']==i and sha256(b).hexdigest()==e['wire']
        total+=json.loads((p/f'{i}.response').read_bytes())['usage']['total_tokens']
        if any(('"historical_opinion": '+json.dumps(opinion,ensure_ascii=False)) in m.get('content','') for m in json.loads(b)['messages'] if isinstance(m.get('content'),str)):
            presented.append(i)
    assert presented and q['ready_ns']<=entries[presented[0]-1]['wall_ns']
    audits=list(items(p/'control/audit.jsonl'))
    closes=[x for x in audits if x['action']=='close']
    first=closes[0]
    k=first['receipt']['execution']
    boundary,=[x for x in events if x['kind']=='boundary' and x['execution']==k]
    clock=list(items(p/'clock.jsonl'))
    change,=[x for x in clock if x['kind']=='renderer_change_after_sample']
    end=first['end']
    last={x['kind']:x for x in clock if x['step']==end}
    assert first['start']<change['step']<=snap['step']<end
    if change['step']==snap['step']:
        assert change['ns']<snap['capture_ns'] and snap['sim_s']==change['sim']

    assert change['ns']<snap['capture_ns']<=q['send_ns']<=q['response_ns']<=q['ready_ns']
    assert last['input']['ns']<last['sample']['ns']<=boundary['wall_ns']
    rows=[]
    initial=None
    high=None
    peak=0.
    other_shift=0.
    for x in items(p/'evaluation/a11.jsonl'):
        o=x['objects']['19']
        if initial is None and x['terminal']:
            initial=x['objects']
        if initial is not None:
            other_shift=max(other_shift,np.linalg.norm(np.subtract(x['objects']['21']['xyz'],initial['21']['xyz'])))
            sides={(g-14)//2 for g,b,ok in x['fingers'] if b==19 and ok}
            if not o['links'] and o['clearance']>0 and sides=={0,1}:
                rise=o['xyz'][2]-initial['19']['xyz'][2]
                peak=max(peak,rise)
                if high is None and rise>.03:
                    high=(x['time'],o['xyz'][1])
        rows.append((x['key'][0],x['time'],any(b==19 for _,b,_ in x['fingers']),1 in o['links'],o['xyz'],x['tcp'],o['clearance']))
    contacts=[]
    for a in closes:
        stage=[r for r in rows if r[0]==a['receipt']['execution']]
        assert len(stage)==25*(a['end']-a['start'])+1
        contacts.append([sum(r[2] for r in stage),len(stage),max(r[-1] for r in stage)*1000])
    support=[]
    for r in reversed(rows):
        if r[2] or not r[3]:break
        support.append(r)
    span=support[0][1]-support[-1][1] if support else 0
    assert events[-1]['unknown'] is unknown and events[-1]['locked'] is unknown
    valid=high is not None and support and support[-1][1]>high[0]
    result=dict(peak_opposed_rise_mm=peak*1000,first_high=high,
                post_high_y_mm=None if high is None else (rows[-1][4][1]-high[1])*1000,
                max_signal_shift_mm=float(other_shift*1000),
                tail_drift_mm=max(np.linalg.norm(np.subtract(v[4],rows[-1][4])) for v in support)*1000 if support else None,
                withdrawal_mm=float(np.linalg.norm(np.subtract(support[-1][5],rows[-1][5]))*1000) if valid else None,
                run=p.name,primary_requests=len(entries),primary_tokens=total,secondary_tokens=q['spent'],
                advisory=opinion,first_delivery_turn=presented[0],change=change['step'],capture=snap['step'],
                blue_pixels=int(blue.sum()),changed_to_red=int(red.sum()),closes_hits_samples_max_gap_mm=contacts,
                send_minus_last_input_ms=(q['send_ns']-last['input']['ns'])/1e6,
                ready_minus_end_sample_ms=(q['ready_ns']-last['sample']['ns'])/1e6,
                send_minus_boundary_ms=(q['send_ns']-boundary['wall_ns'])/1e6,
                net_y_mm=(rows[-1][4][1]-rows[0][4][1])*1000,table_without_fingers_tail_s=span,
                max_offtable_gripped_gap_mm=max([r[-1]*1000 for r in rows if r[2] and not r[3]] or [0]),
                end=events[-1])
    print({k:v for k,v in result.items() if k not in ('advisory','end')},flush=True)
    (out/(tag+'.json')).write_text(json.dumps(result,indent=2))
    return p, blue, scene, snap, change
if __name__=='__main__':
    for tag in ('R06S003','R06S004'):check(tag)
