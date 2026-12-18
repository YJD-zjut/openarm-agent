"""G02 reconstruct exact step coverage, clock skew, wire and physical handoff."""
import base64,hashlib,io,json,sys
from pathlib import Path
import numpy as np
from PIL import Image

def require(ok):
    if not ok: raise ValueError('G02 evidence mismatch')

def check_steps(ticks,trace,audits):
    prev=0
    for a in audits:
        r=a['receipt']
        require(a['start']==prev and a['end']==prev+r['steps'] and r['status']=='segment_finished')
        require(a['scans']==25*r['steps'] and not a['errors'] and not a['late'] and not r['first'])
        prev=a['end']
    require(prev==len(trace) and [x['step'] for x in trace]==list(range(1,prev+1)))
    pair=[r for r in ticks if r['kind'] in ('input','sample')]
    require(len(pair)==2*(prev-10))
    for i,r in enumerate(pair):
        k=11+i//2
        require(r['step']==k and r['kind']==('input','sample')[i%2])
        require(abs(r['sim']-(k-1+i%2)*.05)<1e-7)
        if i: require(r['ns']>pair[i-1]['ns'])
        if not i%2: require(r['u']==trace[k-1]['u'])
    return pair[::2]

def summarize(root):
    hashes={}
    def data(p):
        raw=(root/p).read_bytes()
        hashes[str(p)]=hashlib.sha256(raw).hexdigest()
        return raw
    def lines(p):return list(map(json.loads,data(p).splitlines()))
    log,=root.glob('?'*32+'.jsonl')
    events=lines(log.name)
    audits=lines('control/audit.jsonl')
    ticks=lines('clock.jsonl')
    inputs=check_steps(ticks,lines('evaluation/trace.jsonl'),audits)
    links=[e for e in events if e['kind']=='candidate_link']
    boundary=links[0]['first_boundary_ns']
    frames=[]
    for i in range(1,1+len(list(root.glob('*.response')))):
        c=json.loads(data(f'candidate-{i}.json'))
        raw=data(f'{i}.wire')
        out=data(f'{i}.response')
        require(hashes[f'{i}.wire']==c['wire'] and hashes[f'{i}.response']==c['response_sha'])
        require(json.loads(out)['usage']['total_tokens']==c['spent'])
        messages=json.loads(raw)['messages']
        if i==1:
            source='tap.npz'
        else:
            cid=c['receipt_id']
            require(any(m.get('tool_call_id')==cid for m in messages))
            receipt,=[e for e in events if e['kind']=='receipt' and e['call_id']==cid]
            sample=receipt['result'].get('snapshot_id')
            source=None
            if sample:
                s,=[e for e in events if e['kind']=='sample' and e['snapshot_id']==sample]
                source=str(s['source_index'])+'.npz'
        if source:
            with np.load(io.BytesIO(data(source))) as packet:
                image_message=messages[-1]
                if i==4 and 'tools' not in json.loads(raw):
                    require(image_message==dict(role='user',content='Report now using the available evidence, including any uncertainty. No more actions.'))
                    image_message=messages[-2]
                require(image_message['role']=='user' and isinstance(image_message['content'],list))
                parts=[p for p in image_message['content'] if p['type']=='image_url']
                require(len(parts)==2)
                for p,cam in zip(parts,('agentview','robot0_eye_in_hand')):
                    png=base64.b64decode(p['image_url']['url'].split(',')[1])
                    require(np.array_equal(np.asarray(Image.open(io.BytesIO(png))),packet[cam]))
        frames.append(dict(turn=i,source=source,spent=c['spent'],call=c['call'],
                 linked=any(e['wire']==c['wire'] for e in links),
                 send_ms=(c['send_ns']-boundary)/1e6,ready_ms=(c['ready_ns']-boundary)/1e6))
    mode=json.loads(data('config.json'))['r02_clock']
    return dict(run=root.name,mode=mode,frames=frames,steps=inputs[-1]['step'],
        handoffs=[e for e in events if e['kind']=='handoff'],
        movement=[dict(start=a['start'],end=a['end'],cmd=a['cmd'],
                       first_input_ms=(inputs[a['start']-10]['ns']-boundary)/1e6)
                  for a in audits[2:] if 'xyz' in a['cmd']],
        max_lag_ms=max(abs(x['ns']-x['due_ns']) for x in inputs)/1e6 if mode!='D0' else None,
        longest_gap_ms=max(np.diff([x['ns'] for x in inputs]))/1e6,hashes=hashes)

if __name__=='__main__':
    print(json.dumps([summarize(Path(p)) for p in sys.argv[1:]],indent=2))
