"""Isolated Panda diagnostic. No model or autonomous score."""
import json
import math
import sys
from pathlib import Path
from hashlib import sha256
from r03re_probe import Continuous, config, pins
from r03re_window import DIRECTED
from rua_r05.duplex import DuplexSession
from rua_r05.signal_history import check, one


class Body(Continuous):
    worker_flags = (DIRECTED,)


def run(root, tag):
    split = {'R05D113':False,'R05D114':True}[tag]
    yaw=-45
    pins()
    trace = Path('evaluation/trace.jsonl')
    expected = json.loads(Path('rua_r05/results/S019/closure.json').read_bytes())[1]['hashes']
    for name, digest in expected.items():
        check(sha256((root/name).read_bytes()).hexdigest()==digest, name)
    events = list(map(json.loads,one(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    previews = {e['result']['ref']:e['result']['args'] for e in events
                if e['kind']=='receipt' and 'prediction' in e['result']}
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(source=root.name,split=split,yaw=yaw,role='developer'),f)
    b = Body(config('R04G',paced=True))
    try:
        s = DuplexSession(b,'conditional')
        try:
            s.source='deterministic'
            s.event('order_witness',tag=tag,yaw=yaw,split=split)
            for n,key in enumerate(('p1','turn','p15') if split else ('p1','p15')):
                check(s.actor('obs'+key,'observe',{})['status']=='read','observe')
                args = dict(previews['p15' if key=='turn' else key])
                if key=='turn':
                    args['xyz_m']=list(s.current()['eef'])
                if n:
                    args['yaw_world_rad']=math.radians(yaw)
                p=s.actor('pre'+key,'preview_move',args)
                check(p['status']=='read','preview')
                r=s.actor('exec'+key,'execute_plan',dict(ref=p['ref']))
                print(key,r['status'],r.get('reason'),s.current()['steps'],flush=True)
                if s.unknown or s.current()['locked'] or r['status']!='motion_completed':
                    return
                if not n:
                    check(s.current()['steps']==47 and (b.run/trace).read_bytes().splitlines()==
                          (root/trace).read_bytes().splitlines()[:47],'prefix')
                    s.event('matched_trace',steps=47)
        finally:
            s.close()
    finally:
        b.close()


if __name__=='__main__':
    run(Path(sys.argv[1]),sys.argv[2])
