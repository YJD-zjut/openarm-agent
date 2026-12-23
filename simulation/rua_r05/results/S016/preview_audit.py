"""From simulation, run with python -m rua_r05.results.S016.preview_audit extracted/run."""
import json
import sys
from hashlib import sha256
from pathlib import Path
import numpy as np
from r03_plan import predict


def audit(root):
    hashes = json.loads(Path(__file__).with_name('physical.json').read_bytes())['source_hashes']
    for name, digest in hashes.items():
        if sha256((root/name).read_bytes()).hexdigest() != digest:
            raise ValueError(name)
    events = [json.loads(x) for x in next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()]
    receipts = [e['result'] for e in events if e.get('kind') == 'receipt']
    original = [r for r in receipts if r.get('ref') in ('p1', 'p2')]
    move, = [r for r in receipts if r.get('reason') == 'contact_latch']
    wire = json.loads((root/'10.wire').read_bytes())
    seen = [json.loads(m['content']) for m in wire['messages'] if m['role']=='tool']
    seen_refs = [s for s in seen if s.get('ref') in ('p1','p2')]
    if len(original)!=2 or [s['prediction'] for s in seen_refs]!=[s['prediction'] for s in original]:
        raise ValueError('preview delivery mismatch')
    observations = [r for r in receipts if 'snapshot_id' in r and 'body' in r]
    reports = {}
    for label, index, goal in [('p1',0,original[0]['prediction']['target']),
                               ('p2',0,original[1]['prediction']['target']),
                               ('descent_offline',1,move['resolved'])]:
        sample, = [e for e in events if e.get('kind')=='sample' and e['snapshot_id']==observations[index]['snapshot_id']]
        with np.load(root/f"{sample['source_index']}.npz",allow_pickle=False) as data:
            packet = dict(data)
        np.testing.assert_allclose(packet['eef'], observations[index]['body']['eef'], atol=1e-8, rtol=0)
        result = predict(root/'actual.xml',packet,packet['arm_q'],goal,locate=True)
        for key in ('seconds','joints'):
            result.pop(key)
        if index==0:
            prior = next(r for r in original if r['ref']==label)
            for key in ('current','peak','end','visible_points','samples','expected'):
                if result[key]!=prior['prediction'][key]:
                    raise ValueError((label,key))
        reports[label] = result
    return dict(delivered_before_move=[s['ref'] for s in seen_refs],
                recorded_stop_tcp_m=(np.array(move['resolved']['xyz'])-move['target_minus_actual_world_m']).tolist(),
                static_only=reports)


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
