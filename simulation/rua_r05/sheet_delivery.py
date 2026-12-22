"""Offline actual point-sheet exposure, not attention, correctness or task value."""
import hashlib,json
from pathlib import Path

FIELDS=('measured_sim_s','world_m','valid_3x3','edge_or_missing','depth_span_m','quality')
SCOPE='Historical reads on this capture only. Surface points, not object identities or grasp centers.'


def verify(sheet,events,cutoff):
    samples=[(i,e)for i,e in enumerate(events[:cutoff])if e['kind']=='sample']
    if not samples:raise ValueError('no preceding measured observation')
    i,sample=samples[-1]
    if (sample['snapshot_id'],sample['state']['id'])!=(sheet['snapshot_id'],sheet['state_id']):
        raise ValueError('sheet not on current sampled observation')
    if any(e['kind']=='execution'for e in events[i+1:cutoff]):
        raise ValueError('physical execution after sheet capture')
    if sheet['columns']!=['recall_index','camera','x','y',*FIELDS]:raise ValueError('sheet schema')
    metrics=[e for e in events[:cutoff]if e['kind']=='metric']
    matched=[]
    for row in sheet['rows']:
        if len(row)!=10 or type(row[0])is not int or row[0]<0:raise ValueError('sheet row')
        q=dict(snapshot_id=sheet['snapshot_id'],camera=row[1],x=row[2],y=row[3])
        ids=[]
        for e in metrics:
            v=e['result']
            if (v.get('status')=='read'and v.get('state_id')==sheet['state_id']and v.get('query')==q
                    and all(v.get(f)==r for f,r in zip(FIELDS,row[4:]))):ids.append(e['id'])
        if not ids or row[4]!=sample['state']['time']:raise ValueError('sheet measurement source or time mismatch')
        matched.append(dict(recall_index=row[0],matching_metric_events=ids))
    return matched


def capture_images(root,sample,wire):
    import base64,io
    import numpy as np
    from PIL import Image
    def pixels(a):
        return hashlib.sha256(str(a.shape).encode()+a.tobytes()).hexdigest()
    index=sample['source_index']
    if type(index)is not int or index<0:raise ValueError('capture index')
    path=root/f'{index}.npz'
    if not path.exists():return dict(verified=None,reason='recorded source packet unavailable')
    with np.load(path,allow_pickle=False)as x:
        source={c:pixels(x[c])for c in ('agentview','robot0_eye_in_hand')}
    actual=[]
    for m in wire['messages']:
        if not isinstance(m.get('content'),list):continue
        for item in m['content']:
            if item.get('type')!='image_url':continue
            url=item['image_url']['url']
            if not url.startswith('data:image/')or ';base64,'not in url:continue
            raw=base64.b64decode(url.partition(';base64,')[2],validate=True)
            with Image.open(io.BytesIO(raw))as image:actual.append(pixels(np.asarray(image.convert('RGB'))))
    present={c:h in actual for c,h in source.items()}
    return dict(source_packet=path.name,packet_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                source_rgb_pixel_sha256=source,present_in_wire=present,verified=all(present.values()),
                scope='Decoded RGB pixels present somewhere in model input; not proof of caption alignment, attention or semantic association.')


def audit(root):
    root=Path(root);ledger,=root.glob('?'*32+'.jsonl')
    raw=ledger.read_bytes();events=[json.loads(x)for x in raw.splitlines()]
    if events[-1]['kind']!='end':raise ValueError('closed episode required')
    rows=[]
    for p in sorted(root.glob('*.response'),key=lambda p:int(p.stem)):
        response=json.loads(p.read_bytes());turn=int(p.stem)
        wire=root/f'{turn}.wire';data=wire.read_bytes();w=json.loads(data)
        if len(w['messages'])<3:continue
        head=w['messages'][2]
        if head.get('role')!='user'or not isinstance(head.get('content'),str):continue
        try:sheet=json.loads(head['content'].splitlines()[-1])
        except (ValueError,IndexError):continue
        if not isinstance(sheet,dict)or sheet.get('scope')!=SCOPE:continue
        sha=hashlib.sha256(data).hexdigest()
        cuts=[i for i,e in enumerate(events)if e['kind']=='preflight'and e['turn']==turn and e['wire']==sha]
        if len(cuts)!=1:raise ValueError('missing or ambiguous actual preflight')
        facts=verify(sheet,events,cuts[0])
        delivery=[e for e in events if e['kind']=='delivery'and e['wire']==sha and e['accepted_response']]
        completed=bool(response.get('choices'))and not response.get('error')and bool(delivery)
        sample=next(e for e in reversed(events[:cuts[0]])if e['kind']=='sample')
        rows.append(dict(turn=turn,wire_sha256=sha,response_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
            snapshot_id=sheet['snapshot_id'],state_id=sheet['state_id'],rows=len(facts),
            source_matches=facts,associated_capture_images=capture_images(root,sample,w),
            completed_response_and_delivery_record=completed))
    return dict(run=root.name,configured_selected=sum(e['kind']=='surface_projection'and e['selected']for e in events),
        actual_sheet_wires=len(rows),confirmed_response_wires=sum(r['completed_response_and_delivery_record']for r in rows),
        exposures=rows,ledger_sha256=hashlib.sha256(raw).hexdigest(),model_calls=0,physical_integrations=0,
        scope='Exact recorded measurement content, state/time, preceding input and response pairing only. Recall indexes not independently reconstructed from full unprojected history. Duplicate-valued sources are all listed. No proof of attention, semantic identity, grasp center, calibrated geometry, learning eligibility or physical benefit.')


if __name__=='__main__':
    import sys
    print(json.dumps(audit(sys.argv[1]),indent=2))
