"""Separate image, HTTP, completion, access and delivery. Offline Panda audit."""
import json
from pathlib import Path
import sys
from hashlib import sha256
import numpy as np
from r02_live import message
from rua_r05.signal_history import check, one


def audit(root):
    events = list(map(json.loads,one(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    clock = list(map(json.loads,(root/'clock.jsonl').read_bytes().splitlines()))
    attached = next(e for e in events if e['kind']=='review_attached')
    ref = attached['reference']
    returned = one(e for e in events if e['kind']=='review_motion_returned' and e['reference']==ref)
    check(ref==sha256(returned['call_id'].encode()).hexdigest(), 'reference')
    folder = root/'reviews'/ref
    result = json.loads((folder/'result.json').read_bytes())
    packet = result['packet']
    source = packet['source']
    path = root/f"r05-frame-{source['step']}.npz"
    check(source['run']==root.name and source['evidence']=='sha256:'+sha256(path.read_bytes()).hexdigest(), 'source')
    wire = (folder/'1.wire').read_bytes()
    raw = (folder/'1.response').read_bytes()
    check(sha256(wire).hexdigest()==packet['wire'] and sha256(raw).hexdigest()==packet['response_sha'], 'wire')
    with np.load(path,allow_pickle=False) as frame:
        check(message(frame)==json.loads(wire)['messages'][-1], 'images')
    final = one(r for r in clock if r['kind']=='sample' and r['step']==47)['ns']
    start = one(r for r in clock if r['kind']=='input' and r['step']==11)['ns']
    check(start<=source['capture_ns']<=final<=returned['returned_ns'],'capture window')
    first = one(e for e in events if e['kind']=='preflight' and e['turn']==1)
    charged = one(e for e in events if e['kind']=='charge' and e['turn']==1)
    times = dict(command_start=start, capture=source['capture_ns'], received=source['received_ns'],
                 send=packet['send_ns'], motion_return=returned['returned_ns'],
                 response=packet['response_ns'], ready=packet['ready_ns'],
                 main_preflight=first['wall_ns'],main_charge=charged['wall_ns'])
    reads = [e['id'] for e in events if e['kind']=='review_read' and e['result'].get('reference')==ref]
    def contains(value):
        if isinstance(value,dict):
            return any(contains(x) for x in value.values())
        if isinstance(value,list):
            return any(contains(x) for x in value)
        if isinstance(value,str):
            if value==result['text']:
                return True
            if value.startswith(('{','[')):
                try:
                    return contains(json.loads(value))
                except ValueError:
                    return False
        return False

    delivered=[]
    for e in events:
        if e['kind']!='preflight':
            continue
        raw_in = (root/f"{e['turn']}.wire").read_bytes()
        check(sha256(raw_in).hexdigest()==e['wire'],'root input')
        if any(m['role']=='tool' and contains(m['content'])
               for m in json.loads(raw_in)['messages']):
            delivered.append(e['turn'])
    return dict(ref=ref,step=source['step'],seconds_relative_to_last_sample={k:(v-final)/1e9 for k,v in times.items()},
                reads=reads,delivered=delivered,usage=json.loads(raw)['usage'],
                main_pending_at_review_completion=first['wall_ns']<packet['ready_ns']<charged['wall_ns'])


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
