"""Offline EXP02 join. Wall time for motion onset is bounded by actual samples."""
import gzip,json,sys
from r04_result import duplex,rows,root,events
import numpy as np


def timing(tag):
    d=root/tag
    result=duplex(tag)
    log=events(tag)
    decision,=[e for e in log if e['kind']=='consume_review']
    packet=decision['packet']
    capture=packet['source']['capture_ns']
    t={(r['kind'],r['step']):r for r in rows(d/'clock.jsonl')}
    n=decision['step']
    def ms(ns):return round((ns-capture)/1e6,3)
    stamps={'publish':t['publish',20]['ns'],'receive':packet['source']['received_ns'],
            'send':packet['send_ns'],'response':packet['response_ns'],'ready':packet['ready_ns'],
            'boundary':decision['boundary_ns'],'consume':decision['ns']}
    stream=rows(d/'stream.jsonl')
    for e in stream:
        if e['received_ns'] is not None:
            assert e['captured_ns']<=e['source_publish_ns']<=e['received_ns']<=e['published_ns']
            assert e['packet_sha256']==json.loads((d/'files.json').read_bytes())[('tap.npz' if e['time_s']>3.74 and e['time_s']<3.76 else f"frame-{round(e['time_s']*20)}.npz")]
    result['online_samples']=sum(e['received_ns'] is not None for e in stream)
    if (d/'revision.json').exists():
        change=json.loads((d/'revision.json').read_bytes())
        assert change['proposed']==packet['call'] and change['previous']==decision['prior']
        stamps['revision']=change['ns']
        result['revision']=change['revision']
        result['revision_before_81']=change['ns']<t['sample',81]['ns']
    dispatched=[e for e in log[log.index(decision)+1:] if e['kind']=='dispatch']
    if dispatched:
        dispatch=dispatched[0]
        assert dispatch['wall_ns']>=decision['ns'] and packet['call']
        stamps['dispatch']=dispatch['wall_ns']
        stamps['input']=t['input',n+1]['ns']
        assert stamps['dispatch']<=stamps['input']
        cmds=rows(d/'control/audit.jsonl')
        segment=next(a for a in cmds if a['start']==n)
        finish=segment['end']
        stamps['move_end_sample']=t['sample',finish]['ns']
        stamps['last_sample']=t['sample',result['step']]['ns']
        r=list(map(json.loads,gzip.open(d/'a11.jsonl.gz')))
        pos=np.array([x['objects']['19']['xyz'] for x in r if not x['terminal']]+[r[-1]['objects']['19']['xyz']])
        assert len(pos)==25*result['step']+1
        intent=packet['call'][2]['delta_m'][0]
        hits=np.flatnonzero((pos[n*25+1:finish*25+1,0]-pos[n*25,0])*intent>0)
        if len(hits):
            k=n+int(hits[0])//25+1
            result['first_aligned_sample_sim_ms']=int(2*(hits[0]+1))
            result['wall_bracket_ms']=[ms(t[kind,k]['ns']) for kind in ('input','sample')]
        result['tail_steps']=result['step']-finish
        result['shift_steps']=finish-n
        result['move_dx_mm']=1000*(pos[finish*25,0]-pos[n*25,0])
        result['tail_displacement_mm']=1000*np.linalg.norm(pos[-1]-pos[finish*25])
        result['last_50ms_speed_mm_s']=20000*np.linalg.norm(pos[-1]-pos[-26])
        if tag in ('R04S61','R04S62','R04S63'):
            result['goal_error_mm']=result['dx_mm']-(30 if tag=='R04S61' else -30)
    result['capture_relative_ms']={k:ms(v) for k,v in stamps.items()}
    return result


if __name__=='__main__':
    print(json.dumps([timing(x) for x in sys.argv[1:]],indent=2,allow_nan=False))
