"""Independent time/physics reconciliation. No actuator or model imports, no replay."""
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import re
import sys

import numpy as np
from scipy.spatial.transform import Rotation

from rua_r04.peer_ledger import lines,sha,one


def read(p):
    return json.loads(p.read_bytes())


def ledger(d):
    files=read(d/'files.json')
    raw,=d.glob('?'*32+'.jsonl')
    for f in (raw,d/'control/audit.jsonl',d/'evaluation/trace.jsonl',d/'evaluation/loads.jsonl.gz'):
        assert sha(f.read_bytes())==files[str(f.relative_to(d))],f
    logs=lines(raw.read_bytes())
    boundary=gzip.decompress((d/'boundary.jsonl.gz').read_bytes())
    assert boundary==(d/'control/audit.jsonl').read_bytes()
    segments=lines(boundary)
    rows=lines(gzip.decompress((d/'a11.jsonl.gz').read_bytes()))
    loads=lines(gzip.decompress((d/'evaluation/loads.jsonl.gz').read_bytes()))
    trace=lines((d/'evaluation/trace.jsonl').read_bytes())
    assert len(trace)==segments[-1]['end'] and len(loads)==25*len(trace)
    assert len(rows)==len(loads)+len(segments)
    offset=0
    step=0
    ordered=[]
    ends={}
    for c in segments:
        rx=c['receipt']
        n=rx['steps']
        assert c['start']==step and c['end']==step+n and len(c['samples'])==25*n+1
        for k,sample in enumerate(c['samples']):
            r=rows[offset+k]
            assert r['key']==[rx['execution'],c['revision']]
            assert r['index']==sample[:2] and r['time']==sample[2]
            assert abs(r['time']-(25*step+k)*.002)<1e-8
            if k<25*n:
                assert r['index']==[k//25+1,k%25+1] and not r['terminal']
                f=loads[step*25+k]
                assert f['target']=='19' and abs(r['time']-f['solve_s'])<1e-9
                assert abs(f['post_s']-r['time']-.002)<1e-9
                z=[sum(x['force_N'][2] for x in f['contacts'] if x['role']==kind and x['force_N'] is not None)
                   for kind in ('hand','table','other')]
                assert np.allclose(f['solve_z_N'][:3],z,atol=1e-10,rtol=1e-10)
                ordered.append(r)
            else:
                assert r['index']==[n,26] and r['terminal']
                ends[c['end']]=r
        step+=n
        offset+=25*n+1
    ordered.append(rows[-1])
    return logs,files,segments,ordered,ends,loads,trace


def airborne(r):
    hand={a for a,b,ok in r['fingers'] if ok and b==19}
    return bool(hand&{14,15} and hand&{16,17} and not r['objects']['19']['links'])


def loads_report(d):
    _,_,cmds,rows,ends,loads,_=ledger(d)
    obj=lambda r:r['objects']['19']
    base=obj(ends[cmds[0]['end']])
    last=obj(rows[-1])
    peak=max([obj(r)['xyz'][2]-base['xyz'][2] for r in rows if airborne(r)],default=None)
    start=np.array(base['xyz'])
    dx=1000*(last['xyz'][0]-start[0])
    rot=lambda b:Rotation.from_quat(np.roll(b['quat'],-1))
    tilt=np.degrees(np.arccos(np.clip((rot(last)*rot(base).inv()).as_matrix()[2,2],-1,1)))
    first=next(c for c in cmds if (c['cmd'] or {}).get('until_support'))
    times=[c for c in cmds if c['action']=='release']
    following=[c for c in times if c['start']>=first['start']]
    lower_end=(following[0]['start'] if following else cmds[-1]['end'])
    lower=loads[first['start']*25:lower_end*25]
    report=dict(tag=d.name,steps=cmds[-1]['end'],dx_mm=dx,peak_mm=None if peak is None else peak*1000,
                tilt_deg=tilt,table_end_lower_N=lower[-1]['solve_z_N'][1],
                lower_peak_table_N=max(r['solve_z_N'][1] for r in lower),releases=[],
                lower_window_steps=[first['start'],lower_end],weight_N=lower[-1]['weight_N'],last_error=cmds[-1]['error'])
    for c in times:
        indexes=range(c['start']*25,c['end']*25)
        assert all(rows[i]['action']=='release' for i in indexes)
        # Test target-specific geometry separately from any finger, and solved reactions.
        no_geom=[i for i in indexes if not obj(rows[i])['links'] and not rows[i]['fingers']]
        target_only=[i for i in indexes if not obj(rows[i])['links'] and not any(
            b==19 for _,b,_ in rows[i]['fingers'])]
        no_up=[i for i in indexes if all(z<=0 for z in loads[i]['solve_z_N'][:3])]
        forces=[loads[i]['solve_z_N'][1] for i in indexes]
        report['releases'].append(dict(steps=[c['start'],c['end']],n=len(indexes),
             gap_times_s=[rows[i]['time'] for i in no_geom],
             target_gap_times_s=[rows[i]['time'] for i in target_only],
             no_upward_partner_ms=len(no_up)*2,table_peak_N=max(forces),
             impulse_Ns=.002*sum(forces),positive_table_ms=2*sum(x>0 for x in forces)))
    if times:
        n=times[-1]['end']
        distance=lambda r:float(np.linalg.norm(np.subtract(r['tcp'],obj(r)['xyz'])))
        tail=[ends[n],*rows[n*25:]]
        supported=all(set(obj(r)['links'])=={1} and not r['fingers'] for r in tail)
        away=distance(rows[-1])-distance(ends[n])
        report.update(supported=supported,withdrawal_mm=1000*away,tail_steps=cmds[-1]['end']-n,
                      tail_table_positive_ms=2*sum(r['solve_z_N'][1]>0 for r in loads[n*25:]),
                      strict=bool(supported and away>=.03 and tilt<=10 and dx<=-50 and peak and peak>.03))
    print(d.name,'dx peak',np.round([dx,report['peak_mm'] or 0],4),'lower last',round(report['table_end_lower_N'],4),
          'release',[(r['n'],r['gap_times_s'],round(r['table_peak_N'],3),r['no_upward_partner_ms'])
                     for r in report['releases']],report.get('supported'),report.get('strict'))
    return report


def compare(d):
    log,files,cmds,rows,ends,_,trace=ledger(d)
    ticks=lines((d/'clock.jsonl').read_bytes())
    marks={(t['kind'],t['step']):t['ns'] for t in ticks}
    assert len(marks)==len(ticks)
    delays=[r['step'] for r in ticks if r['kind']=='defer_yield']
    handover=[r['step'] for r in ticks if r['kind']=='yield_hold']
    done=one(log,'end')
    report=dict(tag=d.name,last=cmds[-1]['end'],end_error=cmds[-1]['error'],locked=done['locked'],
                unknown=done['unknown'],deferred=delays,yielded=handover)
    if handover:
        wait,=[c for c in cmds if c['start']==81]
        assert wait['cmd']['hold_steps']==12 and wait['end']==handover[0]<=93
        assert wait['motion_criteria']==dict(position_m=.003,rotation_rad=.045)
        report['request_hold_steps']=12
        report['endpoint_position_error_mm']={str(k):float(np.linalg.norm(
            np.subtract(rows[k*25]['tcp'],wait['cmd']['xyz']))*1000) for k in range(82,handover[0]+1)}
    if d.name=='R04S64':
        assert not list(d.glob('*.response'))
        assert not [r for r in log if r['kind']=='consume_review']
        return report,trace
    packets=[]
    for i in [1,2]:
        wire=re.sub(rb'@R02PNG([a-f0-9]{64})@',lambda m:(d.parent/(m[1].decode()+'.b64')).read_bytes(),
                    (d/f'{i}.wire.refs').read_bytes())
        reply=(d/f'{i}.response').read_bytes()
        packet=read(d/f'candidate-{i}.json')
        assert sha(wire)==files[f'{i}.wire']==packet['wire']
        assert sha(reply)==files[f'{i}.response']==packet['response_sha']
        c,=json.loads(reply)['choices'][0]['message']['tool_calls']
        assert packet['call']==[c['id'],c['function']['name'],json.loads(c['function']['arguments'])]
        packets.append(packet)
    a,b=packets
    state=read(d/'revision.json')
    assert state['authority']=='proposal_only' and state['previous']==a['call'][1:] and state['proposed']==b['call']
    assert state['revision']==('changed' if a['call'][1:]!=b['call'][1:] else 'stable')
    assert b['source']['evidence']=='sha256:'+files['frame-20.npz']
    assert marks['input',20]<=b['source']['capture_ns']<=marks['sample',20]<=marks['publish',20]
    assert marks['publish',20]<=b['source']['received_ns']<=b['send_ns']<=b['response_ns']<=b['ready_ns']<=state['ns']
    stream=lines((d/'stream.jsonl').read_bytes())
    seen=set()
    for e in stream:
        k=round(e['time_s']*20)
        key=k,e['camera']
        assert key not in seen
        seen.add(key)
        assert marks['input',k]<=e['captured_ns']<=e['source_publish_ns']==marks['publish',k]
        assert e['source_publish_ns']<=e['received_ns']<=e['published_ns']
        assert e['packet_sha256']==files['tap.npz' if k==75 else f'frame-{k}.npz']
    report.update(revision=state['revision'],inputs=len(seen),stream_status=dict(Counter(e['status'] for e in stream)),
                  proposal_ready_ms_vs_81=(b['ready_ns']-marks['sample',81])/1e6,
                  recorded_ms_vs_81=(state['ns']-marks['sample',81])/1e6,
                  handoff_ms_vs_81=(marks['yield_hold',handover[0]]-marks['sample',81])/1e6 if handover else None)
    if handover:
        notices=[r for r in ticks if 'notice' in r]
        assert all(r['notice']['ready_ns']==b['ready_ns']<=r['ns'] for r in notices)
    decisions=[r for r in log if r['kind']=='consume_review']
    if not decisions:
        assert done['locked'] and not [r for r in cmds if r['start']>=handover[0]]
        return report,trace
    decision,=decisions
    assert decision['packet']==b and b['ready_ns']<=decision['ns']
    n=decision['step']
    move,tail=[x for x in log[log.index(decision)+1:] if x['kind']=='dispatch']
    assert decision['ns']<=move['wall_ns']<=marks['input',n+1]
    delta=b['call'][2]['delta_m']
    assert np.allclose(np.add(delta,decision['actual']),move['cmd']['xyz'],rtol=0,atol=1e-10)
    assert tail['cmd']['hold_steps']==12
    assert move['execution']==cmds[-2]['receipt']['execution'] and cmds[-2]['start']==n
    positions=np.array([r['objects']['19']['xyz'] for r in rows])
    k=cmds[-2]['end']
    displacement=(positions[-1]-positions[n*25])*1000
    directed=(positions[n*25:,0]-positions[n*25,0])*np.sign(delta[0])*1000
    report.update(consume_step=n,shift_steps=k-n,tail_steps=cmds[-1]['end']-k,
                  held_samples=sum(airborne(r) for r in rows[n*25:]),total_samples=len(rows)-n*25,
                  displacement_mm=displacement.tolist(),delivery_count=len(packets),
                  first_1mm_sim_ms=int(np.flatnonzero(directed>=1)[0])*2 if np.max(directed)>=1 else None,
                  residual_tail_mm=float(np.linalg.norm(positions[-1]-positions[k*25])*1000),
                  final_50ms_speed_mm_s=float(np.linalg.norm(positions[-1]-positions[-26])*20000))
    return report,trace


if __name__=='__main__':
    if not __debug__:raise RuntimeError('enable assertions')
    src=Path(os.environ['OPENARM_SIM_ROOT'])/'R04M-sources'/sys.argv[1]/'r03c_data'
    out=Path(os.environ['R04_OUTPUT'])
    traces={}
    for tag in sys.argv[2:]:
        if tag.startswith('R04S6'):
            report,traces[tag]=compare(src/tag)
            print(tag,report.get('revision'),report.get('consume_step'),report['deferred'],report['yielded'],
                  report.get('displacement_mm'),report['locked'],report['end_error'])
        else:
            report=loads_report(src/tag)
        (out/(tag+'.json')).write_text(json.dumps(report,indent=2,allow_nan=False))
    if 'R04S64' in traces:
        traces['R04S31']=lines((src/'R04S31/evaluation/trace.jsonl').read_bytes())
        for tag,n in [('R04S31',90),('R04S63',89),('R04S65',90)]:
            assert traces[tag][:n]==traces['R04S64'][:n],tag
            print(tag,'trace matches S64',n)
