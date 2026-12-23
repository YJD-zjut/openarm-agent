"""S016 single decision, no execution. Use only pre-turn inputs for prediction."""
from pathlib import Path
import json
import sys
from hashlib import sha256
import numpy as np
from r03_plan import predict
from r04b_window import room
from r01_v2_count import count
from rua_r05.endpoint_probe import check, one, run


def build(root):
    src = (root/'10.wire').read_bytes()
    before = []
    with one(root.glob('?'*32+'.jsonl')).open() as stream:
        for event in map(json.loads, stream):
            if event['kind']=='preflight' and event['turn']==10:
                check(event['wire']==sha256(src).hexdigest(), 'wire')
                break
            before.append(event)
        else:
            raise ValueError('preflight')
    sample = [e for e in before if e['kind']=='sample'][-1]
    messages = json.loads(src)['messages']
    call = one(messages[-2]['tool_calls'])
    check(call['function']['name']=='lower_until_support' and
          messages[-1]['tool_call_id']==call['id'], 'source')
    receipt = json.loads(messages[-1]['content'])
    check(receipt['status']=='not_started', 'state')
    xyz = json.loads(call['function']['arguments'])['xyz_m']
    with np.load(root/f"{sample['source_index']}.npz",allow_pickle=False) as data:
        packet = dict(data)
    check(sample['snapshot_id'] in src.decode(), 'observation')
    goal = dict(xyz=xyz, quat=packet['quat'].tolist())
    pred = predict(root/'actual.xml',packet,packet['arm_q'],goal,locate=True)
    context = dict(source='static estimate for prior requested point with current orientation; no motion',
                   snapshot=sample['snapshot_id'], target=goal, limits=pred['limits'])
    rows = []
    for mode in ('original','target','overlap','overlap','target','original'):
        w = json.loads(src)
        if mode!='original':
            extra = dict(context)
            if mode=='overlap':
                for k in ('samples','expected','peak','end','overlap_location'):
                    extra[k]=pred[k]
            w['messages'][-1]['content']=json.dumps(dict(receipt,diagnostic=extra),separators=(',',':'))
        w['max_tokens']=4096
        n=count(w)
        w['max_tokens']=room(n)
        check(count(w,output_limit=w['max_tokens'],adaptive=True,engine_window=True)==n,'count')
        check(mode!='original' or w==json.loads(src),'control')
        raw=src if mode=='original' else json.dumps(w).encode()
        rows.append((dict(tag=f'R05D{86+len(rows):03}',turn=10,mode=mode,
                          prompt=n,limit=w['max_tokens'],sha=sha256(raw).hexdigest()),raw))
    return rows


if __name__=='__main__':
    rows=build(Path(sys.argv[1]))
    meta=[r for r,_ in rows]
    if len(sys.argv)==2:
        print(json.dumps(meta,indent=2))
    else:
        from r01_v2_agent import send_http
        check(meta==json.loads(Path(sys.argv[2]).read_bytes()),'manifest')
        run(rows,Path(sys.argv[3]),send_http)
