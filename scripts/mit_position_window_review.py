#!/usr/bin/env python3
"""Offline per-joint receive-time velocity review; no ROS, sockets or actuation.

Quantization intervals cover the transmitted position bin only. They are not
confidence intervals or bounds on physical TCP, internal sampling or latency.
"""
import argparse
from collections import deque
import hashlib
import json
import math
from pathlib import Path
from analyze_mit_tracking_offline import decode_command, decode_feedback
from evaluate_mit_fixed_trial import encoding_profile


def interval_review(dq,dt,step,limit,time_uncertainty=0.):
    if not all(math.isfinite(x) for x in (dq,dt,step,limit,time_uncertainty)):
        raise ValueError('Nonfinite window input')
    if dt<=0 or step<=0 or limit<=0 or time_uncertainty<0:
        raise ValueError('Invalid window input')
    # Each endpoint lies in a bin of width step; the difference uncertainty is +/-step.
    dt_min,dt_max=dt-2*time_uncertainty,dt+2*time_uncertainty
    if dt_min<=0:
        return dict(classification='unavailable',reason='Time uncertainty spans zero duration')
    speed=abs(dq)/dt
    lower=max(0.,abs(dq)-step)/dt_max
    upper=(abs(dq)+step)/dt_min
    status=('above_quantization_band' if lower>limit else
            'below_limit' if upper<=limit else 'boundary_uncertain')
    return dict(classification=status,signed_velocity_rad_s=dq/dt,abs_velocity_rad_s=speed,
                interval_lower_rad_s=lower,interval_upper_rad_s=upper,
                position_code_step_rad=step,limit_rad_s=limit,
                endpoint_time_uncertainty_sec=time_uncertainty)


class JointWindowReview:
    def __init__(self,step=25/65535,limit=.12,window=.10,tolerance=.02,max_gap=.025,time_uncertainty=0.):
        if window<=0 or not 0<tolerance<window or max_gap<=0:
            raise ValueError('Invalid time-window settings')
        self.step,self.limit,self.window,self.tolerance,self.max_gap,self.time_uncertainty=step,limit,window,tolerance,max_gap,time_uncertainty
        self.history={}

    def observe(self,joint,t,q,phase,row_index,reported_velocity=None):
        if not math.isfinite(t) or not math.isfinite(q): raise ValueError('Nonfinite feedback')
        history=self.history.setdefault(joint,deque())
        if history and t<=history[-1]['t']:
            raise ValueError('Joint receive timestamps must strictly increase')
        if history and history[-1]['phase']!=phase: history.clear()
        history.append(dict(t=t,q=q,phase=phase,row_index=row_index,reported_velocity=reported_velocity))
        while history and t-history[0]['t']>self.window+self.tolerance+self.max_gap: history.popleft()
        event=dict(joint=joint,phase=phase,current=dict(history[-1]),runtime_action='none; offline review only')
        candidates=[(i,x) for i,x in enumerate(history) if self.window-self.tolerance-1e-12<=t-x['t']<=self.window+self.tolerance+1e-12]
        if not candidates:
            return dict(event,classification='unavailable',reason='Window warmup or missing endpoint; never interpreted as zero speed')
        index,previous=min(candidates,key=lambda pair:abs(t-pair[1]['t']-self.window))
        selected=list(history)[index:]
        gap=max(b['t']-a['t'] for a,b in zip(selected,selected[1:]))
        if gap>self.max_gap:
            return dict(event,classification='unavailable',reason='Feedback gap exceeds review pairing rule',max_gap_sec=gap)
        result=interval_review(q-previous['q'],t-previous['t'],self.step,self.limit,self.time_uncertainty)
        return dict(event,previous=dict(previous),dt_sec=t-previous['t'],dq_rad=q-previous['q'],max_gap_sec=gap,**result)


def save_event(stream,event):
    """Flush the complete event before any future caller decides to stop publishing."""
    stream.write(json.dumps(event,allow_nan=False)+'\n')
    stream.flush()


def replay(path,ranges,phase='reentry',limit=.12,time_uncertainty=0.,event_stream=None):
    raw=path.read_bytes()
    rows=([json.loads(x) for x in raw.splitlines() if x.strip()] if path.suffix=='.jsonl' else json.loads(raw)['rows'])
    monitor=JointWindowReview(limit=limit,time_uncertainty=time_uncertainty)
    stats={str(j):dict(counts={},peak=None,events=[]) for j in range(1,8)}
    commands,actual={},{}
    for index,row in enumerate(rows):
        if row.get('bus','can0')!='can0': continue
        ident,t,data=row['id'],row['t'],bytes.fromhex(row['data'])
        if ident&0xe0000000: raise ValueError('CAN flags require separate fault review')
        if 1<=ident<=7 and len(data)==8 and data[:7]!=b'\xff'*7:
            commands[ident]=dict(t=t,row_index=index,**decode_command(data,*ranges[ident]))
        if not 17<=ident<=23 or len(data)!=8: continue
        j=ident-16; feedback=decode_feedback(data,*ranges[j],j)
        actual[j]=dict(t=t,row_index=index,**feedback)
        if row['phase']!=phase: continue
        event=monitor.observe(j,t,feedback['q'],row['phase'],index,feedback['v'])
        item=stats[str(j)]; c=event['classification']; item['counts'][c]=item['counts'].get(c,0)+1
        if 'abs_velocity_rad_s' in event and (item['peak'] is None or event['abs_velocity_rad_s']>item['peak']['abs_velocity_rad_s']):
            item['peak']=event
        if c in ('boundary_uncertain','above_quantization_band'):
            # Preserve the exact input rows/times, bounds and all available seven-axis context.
            event['all_joint_feedback']={str(k):dict(v,age_sec=t-v['t']) for k,v in actual.items()}
            event['all_joint_commands']={str(k):dict(v,age_sec=t-v['t']) for k,v in commands.items()}
            if event_stream is not None: save_event(event_stream,event)
            item['events'].append(event)
    return dict(offline_only=True,runtime_integration_performed=False,execution_allowed=False,
                source=str(path),source_sha256=hashlib.sha256(raw).hexdigest(),phase=phase,limit_rad_s=limit,
                endpoint_time_uncertainty_sec=time_uncertainty,joints=stats,
                review_code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                limitations=['Each joint uses its own host receive timestamps, not executor-loop time.',
                    'Bounds cover communication position quantization and stated time sensitivity only.',
                    'Host receive times are not validated motor sampling times; physical velocity remains uncalibrated.',
                    'Overlapping windows are not independent repetitions; unavailable is never zero or a pass.',
                    'Boundary uncertainty is a review condition, not permission to continue moving.',
                    'No old executor, monitoring threshold, runtime controller or gain is changed.'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture',type=Path);p.add_argument('--ranges',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--time-uncertainty-ms',type=float,default=0.)
    a=p.parse_args()
    if a.output.exists(): p.error('Preserve existing results; choose a new output')
    events=a.output.with_suffix('.events.jsonl')
    with events.open('x') as stream:
        result=replay(a.capture,encoding_profile(json.loads(a.ranges.read_text())),time_uncertainty=a.time_uncertainty_ms/1000,event_stream=stream)
    result['events_file']=str(events)
    with a.output.open('x') as f: json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps({j:dict(counts=x['counts'],peak=x['peak']) for j,x in result['joints'].items() if j=='4'},indent=2))


if __name__=='__main__': main()
