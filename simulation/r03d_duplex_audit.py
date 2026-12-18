"""Align an actual autonomous successor with its input and first sampled response."""
import json,math,sys
from pathlib import Path
from r02_clock_check import summarize,require

def reconcile(run):
    out=summarize(run)
    def rows(f):return list(map(json.loads,f.read_bytes().splitlines()))
    events=rows(next(run.glob('?'*32+'.jsonl')))
    ticks=rows(run/'clock.jsonl')
    audits=rows(run/'control/audit.jsonl')
    samples={e['step']:e for e in ticks if e['kind']=='sample'}
    inputs={e['step']:e for e in ticks if e['kind']=='input'}
    links=[e for e in events if e['kind']=='candidate_link']
    for link in links:
        turn=link['turn']
        frame=out['frames'][turn-1]
        ready=link['ready_ns']
        require(link['send_ns']<=link['response_ns']<=ready<=link['wall_ns'])
        frame['steps_during_request']=[i for i,v in inputs.items() if link['send_ns']<=v['ns']<=link['response_ns']]
        frame['prefix_steps_during_request']=[i for i in frame['steps_during_request'] if i<=audits[4]['end']]
        if not link['call'] or link['call'][1]!='move':continue
        done=[e for e in out['handoffs'] if e['turn']==turn]
        if not done or done[0]['status']!='motion_completed':
            frame['effect']='unverified'
            continue
        start=link['handoff_steps']
        a,=[e for e in audits if e['start']==start and e['end']==done[0]['steps']]
        d,=[e for e in events if e['kind']=='dispatch' and e['execution']==a['receipt']['execution']]
        require(ready<=d['wall_ns']<=done[0]['wall_ns'])
        require(d['cmd']['xyz']==link['call'][2]['xyz_m'])
        if a['start']==a['end']:
            frame['effect']='confirmed zero-step; no physical input'
            frame['ready_to_dispatch_ms']=(d['wall_ns']-ready)/1e6
            continue
        i=start+1
        require(ready<=d['wall_ns']<=inputs[i]['ns']<=samples[i]['ns']<=done[0]['wall_ns'])
        frame['successor']=dict(first_step=i,end=a['end'],
            ready_to_dispatch_ms=(d['wall_ns']-ready)/1e6,
            dispatch_to_input_ms=(inputs[i]['ns']-d['wall_ns'])/1e6,
            input_to_sample_ms=(samples[i]['ns']-inputs[i]['ns'])/1e6,
            first_observed_tcp_delta_mm=1000*math.dist(samples[start]['eef'],samples[i]['eef']),
            endpoint_error_mm=1000*math.dist(samples[a['end']]['eef'],d['cmd']['xyz']))
    return out

if __name__=='__main__':
    print(json.dumps([reconcile(Path(x)) for x in sys.argv[1:]],indent=2))
