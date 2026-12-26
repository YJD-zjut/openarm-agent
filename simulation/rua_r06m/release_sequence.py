"""Monitor. Offline dynamics, authorization and actual goal evidence in Panda originals.

Intentionally do not use Scientist's score, counterfactual switches or replay.
"""
import json
from hashlib import sha256
import os
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
from scipy.spatial.transform import Rotation

from .exchange_review import audit as exchange
from .suffix_review import rows


OUT = Path(os.environ['R04_OUTPUT'])
MAP = {'S001':'12','S002':'12','S010':'10','D003':'10','D004':'D4','D005':'D5'}


def directory(label):
    p, = (OUT.parent/('I01-R06PACK'+MAP[label])/('R06'+label)).glob('?'*32)
    return p


def sides(r,b):
    hits = {f for f,k,ok in r['fingers'] if ok and k==b}
    assert not hits - {14,15,16,17}
    return sorted({int(f>=16) for f in hits})


def geom(r,b):
    return r['objects'][str(b)]


def table(r,b):
    links=geom(r,b)['links']
    material=[pair for pair in r['pairs'] if set(pair[2:4])=={1,b}]
    assert links==[1]*len(material)
    for pair in material:
        j=pair[2:4].index(1)
        assert pair[j]==6
        np.testing.assert_allclose(np.array(pair[6])*(1 if j==0 else -1),[0,0,1],atol=1e-8)
    return bool(material)


def delta(rows,what):
    points=np.asarray([what(r) for r in rows])
    return dict(net_mm=((points[-1]-points[0])*1e3).tolist(),
                max_from_start_mm=float(np.linalg.norm(points-points[0],axis=1).max()*1e3),
                max_from_end_mm=float(np.linalg.norm(points-points[-1],axis=1).max()*1e3))


def intervals(stream, predicate):
    spans=[]
    for x in stream:
        if not predicate(x):
            continue
        t=x['time']
        if not spans or t-spans[-1][1]>.0020001: # audit cadence only
            spans.append([t,t])
        else:
            spans[-1][1]=t
    return [dict(start=a,end=b,duration_s=b-a) for a,b in spans]


def series_hash(points):
    # Only remove action identities and derived interpretation; retain physical sequence.
    h=sha256()
    for r in points:
        h.update(json.dumps([r[k] for k in ('time','ctrl','tcp','basis','pads',
                                            'pairs','fingers','objects')],sort_keys=True,
                            allow_nan=False,separators=(',',':')).encode()+b'\n')
    return h.hexdigest()


def physical(root,tag):
    ledger,=root.glob('?'*32+'.jsonl')
    log=list(rows(ledger))
    ops=list(rows(root/'control/audit.jsonl'))
    disp=[e for e in log if e['kind']=='dispatch']
    assert len(set(d['execution'] for d in disp))==len(disp)==len(ops)-1
    assert ops[0]['receipt']['execution']=='init'
    assert all((d['execution'],d['cmd'])==(a['receipt']['execution'],a['cmd'])
               for d,a in zip(disp,ops[1:]))
    clock=[r for r in rows(root/'clock.jsonl') if r['kind']=='input']
    assert [r['step'] for r in clock]==list(range(ops[0]['end']+1,ops[-1]['end']+1))
    assert log[-1]['kind']=='end'
    unknown=log[-1]['unknown']
    acks=[ev for ev in log if ev['kind']=='unverified_ack']
    if unknown:
        ack,=acks
        assert ack['execution']==disp[-1]['execution']
        assert log[-1]['locked'] and ops[-1]['receipt']['status']=='unknown'
        assert not any(e['kind'] in ('authorized','dispatch','execution','effect') for e in log[log.index(ack):])
        assert clock[-1]['ns']<=ack['wall_ns']
    else:
        assert not acks and not log[-1]['locked']
    by_op={o['receipt']['execution']:[] for o in ops}
    # S001 may be long. Hash only the matched prefix in the controlled comparison.
    target=21 if tag in ('S001','S002') else 19
    k=max(i for i,a in enumerate(ops) if a['action']=='release')
    release=ops[k]
    matched=target==19
    streams=rows(root/'evaluation/a11.jsonl')
    for x in streams:
        if matched or x['key'][0]==release['receipt']['execution']:
            by_op[x['key'][0]].append(x)
    for i,o in enumerate(ops):
        if not matched and i!=k:
            continue
        if i:
            assert o['start']==ops[i-1]['end']
        seq=by_op[o['receipt']['execution']]
        assert len(seq)==(o['end']-o['start'])*25+1
        assert o['end']-o['start']==o['receipt']['steps']
        for j,r in enumerate(seq):
            assert abs(o['start']*.05+j*.002-r['time'])<1e-8
            assert r['terminal']==(j==len(seq)-1)
            assert r['index']==([o['end']-o['start'],26] if r['terminal'] else [j//25+1,j%25+1])
        if i and (not unknown or i<len(ops)-1):
            assert o['receipt']['status']=='segment_finished'
    r0=by_op[release['receipt']['execution']]
    # Verify clearance independently from oriented-box dimensions in this run.
    world=ElementTree.parse(root/'actual.xml').find('worldbody')
    obj=list(world.iter('body'))[target-1]
    boxes=np.array([list(map(float,g.attrib['size'].split())) for g in obj.findall('geom')
                    if g.get('type')=='box'])
    assert len(boxes) and np.allclose(boxes,boxes[0])
    pad=[float(g.get('size').split()[2]) for g in world.iter('geom')
         if 'pad_collision' in g.get('name','') and 'gripper0_' in g.get('name','')]
    assert len(pad)==2
    allowed=min(pad)
    masks=[]
    for r in r0:
        o=geom(r,target)
        e=Rotation.from_quat(np.roll(o['quat'],-1)).as_matrix()
        gap=o['xyz'][2]-np.abs(e[2])@boxes[0]
        assert abs(gap-o['clearance'])<1e-9
        linked=table(r,target)
        valid=sides(r,target)
        masks.append(dict(index=r['index'],time=r['time'],linked=linked,pair=valid,
                          gap_mm=float(1e3*gap),error=r['error']))
    assert masks[0]['linked']
    airborne=[x for x in masks if not x['linked']]
    single=[x for x in airborne if len(x['pair'])<2]
    invalid=[x for x in masks if x['error']]
    first=invalid[0] if invalid else None
    if first:
        assert release['receipt']['first']['sample']==first['index']
        assert first['error']==release['receipt']['first']['reason']=='release support lost'
        assert first==(single[0] if release['cmd'].get('release_continuity') else airborne[0])
    assert bool(first)==unknown
    confirmed=intervals(r0,lambda x:not geom(x,target)['links'])
    result=dict(run=root.name,tag=tag,unknown=unknown,dispatches=len(disp),
                command=release['cmd'],actual_steps=release['end']-release['start'],
                n=len(r0),table_missing=len(airborne),unpaired_and_off=len(single),
                first_error=first,last=masks[-1],first_gap=airborne[0] if airborne else None,
                off_intervals=confirmed,peak_gap_mm=max(m['gap_mm'] for m in masks),
                min_gap_mm=min(m['gap_mm'] for m in masks),
                tcp=delta(r0,lambda r:r['tcp']),pad_bound_mm=allowed*1e3,
                object=delta(r0,lambda r:geom(r,target)['xyz']),
                stop_confirmed=release['receipt'].get('stop_confirmed'),
                release_prefix_150=series_hash(r0[:150]),full_release_hash=series_hash(r0))
    if matched:
        assert release['start']==182 and k==11
        prefix=[r for a in ops[:k] for r in by_op[a['receipt']['execution']]]
        result.update(prefix=series_hash(prefix),prefix_rows=len(prefix),
                      commands=sha256(json.dumps([(o['cmd'],o['end'])for o in ops[1:k]],
                                  sort_keys=True).encode()).hexdigest())
        assert all(r['action']=='release' for r in r0)
        result['at_6_10']=masks[134]
        result['at_6_13']=masks[137]
        if tag=='S010':
            join,=[e for e in log if e['kind']=='research_followup']
            cut=log.index(join)
            answers=[e for e in log if e['kind']=='answer']
            assert log[cut-1]==answers[0] and answers[0]['turn']==join['after_turn']==21
            kept=[d['execution'] for d in log[:cut] if d['kind']=='dispatch']
            physical=[x for key in kept for x in by_op[key]]
            hold=intervals(physical,lambda x:len(sides(x,19))==2 and not geom(x,19)['links']
                           and geom(x,19)['clearance']>.03)
            assert len(hold)==1
            edge=physical[-1]
            report=dict(task_transition=join['id'],first_dispatches=len(kept),
                        second_dispatches=len(disp)-len(kept),last_time_s=edge['time'],
                        free_bilateral_gt30mm=hold,clearance_mm=geom(edge,19)['clearance']*1e3)
            total=0
            grip=[]
            for turn in range(1,31):
                w=json.loads((root/f'{turn}.wire').read_bytes())
                packet=json.loads((root/f'{turn}.response').read_bytes())
                u=packet['usage']
                assert u['total_tokens']==u['completion_tokens']+u['prompt_tokens']
                total+=u['total_tokens']
                assert any(e['turn']==turn and e['spent']==total for e in log if e['kind']=='charge')
                if turn<=21:
                    assert join['task'] not in json.dumps(w)
                if turn==22:
                    assert any(m['role']=='user' and m['content']==join['task'] for m in w['messages'])
                if turn in (22,27):
                    tool,=[t['function'] for t in w['tools'] if t['function']['name']=='gripper']
                    grip.append(tool)
                if turn==27:
                    call,=packet['choices'][0]['message']['tool_calls']
                    assert call['function']['name']=='gripper' and json.loads(call['function']['arguments'])==dict(
                        command='open',drive_steps=14,release_continuity='hand_or_table')
                if turn==30:
                    assert packet['choices'][0]['message']['content']==answers[1]['text']
                    images=[m['content'][0]['text'] for m in w['messages']
                            if isinstance(m.get('content'),list) and m['content'][0]['type']=='text']
                    report['past_capture_head']=[a[:109] for a in images if 'Sensor capture' in a]
            assert grip[0]==grip[1]
            assert set(report.keys()) >= {'past_capture_head'}
            report.update(requests=30,tokens=total,gripper=grip[0],answers=answers,
                          exchange=exchange(10,'I01-R06PACK10'))
            result['autonomy']=report
        if tag=='D005':
            wd=by_op[ops[k+1]['receipt']['execution']]
            tail=[]
            for r in reversed(r0+wd):
                if not table(r,target) or r['fingers']:break
                tail.append(r)
            assert tail and len(tail)>=len(wd)
            settled=[r for r in prefix if r['key'][0]!='init']+r0+wd
            result['withdrawal']=dict(tcp=delta(wd,lambda r:r['tcp']),
                tcp_since_unfingered=delta(tail[::-1],lambda r:r['tcp']),
                neighbor_after_reset=delta(settled,lambda r:geom(r,21)['xyz']),
                object_after_reset=delta(settled,lambda r:geom(r,19)['xyz']),
                object=delta(tail[::-1],lambda r:geom(r,19)['xyz']),
                neighbor=delta(prefix+r0+wd,lambda r:geom(r,21)['xyz']),
                table_no_finger_s=tail[0]['time']-tail[-1]['time'])
    (OUT/(tag+'.json')).write_text(json.dumps(result,indent=2,allow_nan=False))
    print(tag, result['table_missing'],len(single), first and first['index'],masks[-1],
          'tcp/gap',round(result['tcp']['max_from_start_mm'],3),round(result['peak_gap_mm'],3),flush=True)
    return result


if __name__=='__main__':
    reports={t:physical(directory(t),t) for t in MAP}
    controlled=[reports[t] for t in ('S010','D003','D004','D005')]
    assert all(len({r[key] for r in controlled})==1 for key in ('prefix','commands'))
    assert len({r['release_prefix_150'] for r in controlled[1:]})==1
    assert all(r['at_6_10']['pair']==[1] and not r['at_6_10']['linked'] for r in controlled[1:])
    assert controlled[2]['full_release_hash']==controlled[3]['full_release_hash']
    print('Actual physical fields agree through matched prefix, D003/4/5 150 release scans and D004/5 opening.')
