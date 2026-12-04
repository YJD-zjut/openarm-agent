#!/usr/bin/env python3
"""Replay the proposed operating policy without importing ROS or opening CAN."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import time
from analyze_mit_tracking_offline import decode_feedback
from evaluate_mit_fixed_trial import encoding_profile
from mit_operating_monitor import OperatingMonitor,OperatingPolicy
from mit_position_window_review import save_event


def replay(path,ranges,event_stream=None):
    raw=path.read_bytes(); rows=[json.loads(x) for x in raw.splitlines() if x.strip()]
    monitor=OperatingMonitor(); counts={str(j):Counter() for j in range(1,8)};events=[]
    start=time.perf_counter()
    for i,row in enumerate(rows):
        if row.get('bus','can0')!='can0' or not 17<=row['id']<=23:continue
        j=row['id']-16; data=bytes.fromhex(row['data'])
        if len(data)!=8:raise ValueError('Unexpected feedback length')
        f=decode_feedback(data,*ranges[j],j)
        event=monitor.observe(j,row['t'],f['q'],f['v'],f['state'],row['phase'],i)
        counts[str(j)][event['decision']]+=1
        if event['decision'] not in ('within_operating_policy','warmup'):
            if event_stream is not None:save_event(event_stream,event)
            events.append(event)
    return dict(offline_only=True,execution_allowed=False,policy=OperatingPolicy().to_dict(),
                source=str(path),source_sha256=hashlib.sha256(raw).hexdigest(),counts=counts,events=events,
                replay_compute_sec=time.perf_counter()-start,
                limitations=['Replay covers recorded samples only; truncated motions cannot validate the remaining path.',
                    'No ROS or physical CAN I/O; compute time is not proof of runtime deadlines.',
                    'Policy is a new proposal, requiring explicit approval before use.'])


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path)
    p.add_argument('--ranges',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():p.error('Choose a new output')
    with a.output.with_suffix('.events.jsonl').open('x') as stream:
        r=replay(a.capture,encoding_profile(json.loads(a.ranges.read_text())),stream)
    with a.output.open('x') as f:json.dump(r,f,indent=2)
    print(json.dumps(dict(counts=r['counts'],events=len(r['events']),replay_compute_sec=r['replay_compute_sec']),indent=2))


if __name__=='__main__':main()
