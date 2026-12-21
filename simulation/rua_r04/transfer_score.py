"""Independent packet/effect reader. Never imported by a controller or policy."""
from collections import Counter
from hashlib import sha256
from io import BytesIO
import base64
import gzip
import json
import os
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from evaluate import evaluate
from rua_f.loads import channels


def digest(data):
    return sha256(data).hexdigest()


def rows(p):
    return list(map(json.loads,p.read_bytes().splitlines()))


def one(log,kind,seq=None):
    out,=[e for e in log if e['kind']==kind and (seq is None or e['sequence']==seq)]
    return out


def validate_inference(p,stream,turn,record):
    read=lambda suffix:json.loads((p/f'{turn}.{suffix}.json').read_bytes())
    wire=(p/f'{turn}.request.json').read_bytes()
    assert read('proposal')==record and digest(wire)==record['wire']
    reply=read('response')
    assert not record['error'] and reply['delivery']=='reply_received'
    assert reply['bridge_request_id']==record['bridge'] and reply['client_request_id']==record['client']
    msg=reply['choices'][0]['message']
    if record['call'] is None:
        assert not msg.get('tool_calls')
    else:
        call,=msg['tool_calls']
        assert call['id']==record['call']['id'] and call['function']['name']=='shift_world'
        assert json.loads(call['function']['arguments'])==dict(delta_m=record['call']['delta_m'])
    evidence=[f for f in stream if f['evidence'] in record['evidence']]
    assert [e['evidence'] for e in evidence]==record['evidence'] and len(evidence)==2
    assert evidence[0]['state_id']==evidence[1]['state_id']
    assert [e['camera'] for e in evidence]==['d415','d435']
    for image,e in zip(json.loads(wire)['messages'][-1]['content'],evidence,strict=True):
        raw=(p/'stream'/e['file']).read_bytes()
        assert 'sha256:'+digest(raw)==e['evidence']
        with np.load(BytesIO(raw)) as a:
            assert int(a['capture_ns'])==e['captured_ns']
            assert json.loads(str(a['body']))['time_s']==e['time_s']
            rgb=np.asarray(Image.open(BytesIO(base64.b64decode(image['image_url']['url'].split(',')[1]))))
            assert np.array_equal(rgb,a['rgb'])
        clock=[e['captured_ns'],e['received_ns'],e['sensor_ready_ns'],e['published_ns'],
               record['received_ns'],record['start_ns'],record['end_ns'],record['ready_ns']]
        assert clock==sorted(clock)
    return dict(wire=digest(wire),capture_s=evidence[0]['time_s'],start=record['start_ns'],
                tokens=reply['usage']['total_tokens'],worker_s=reply['seconds'],
                service_roundtrip_s=(record['end_ns']-record['start_ns'])*1e-9,
                ready=record['ready_ns'],proposal=record['call'] and record['call']['delta_m'])


def score(p):
    log=rows(p/'activity.jsonl')
    read=lambda name:json.loads((p/(name+'.json')).read_bytes())
    assert all(x['run']==p.name for x in log)
    assert all(a['ns']<=b['ns'] and a['sim_s']<=b['sim_s'] for a,b in zip(log,log[1:]))
    stream=rows(p/'stream.jsonl')
    ops=read('operations')
    w=read('window')
    assert w['T1']['t']==one(log,'before_follow')['sim_s'] and w['T2']['t']==one(log,'after_follow')['sim_s']
    result=dict(run=p.name,tag='W01',locked=[w[k]['locked'] for k in ('T1','T2')],interruption=w['interrupted'])
    assert ops[0]['tool']=='execute_grasp_attempt'
    if log[0]['kind']=='case':
        case=one(log,'case')
        boundary=one(log,'pick_boundary')
        consume=one(log,'consume')
        pending=one(log,'pending_only')
        first=validate_inference(p,stream,1,pending['packet'])
        updated=validate_inference(p,stream,2,consume['packet'])
        assert first['ready']<=pending['ns']<=one(log,'control_before_integration',1)['ns']
        assert one(log,'intervention')['sim_s']==updated['capture_s']
        assert one(log,'second_available')['ns']<=updated['start']<=updated['ready']<=consume['ns']
        assert boundary['ns']<=consume['ns']
        assert (updated['start']<boundary['ns'])==(case['mode']=='live')
        assert (updated['proposal'] is not None)==(len(ops)==2)
        ready_before=[e['time_s'] for e in stream if e['published_ns']<=updated['ready']]
        result.update(tag=case['tag'],mode=case['mode'],condition=case['condition'],first=first,updated=updated,
                      ready_rel_boundary_ms=(updated['ready']-boundary['ns'])*1e-6,
                      last_frame_published_before_reply_s=max(ready_before,default=None),
                      consume_s=consume['sim_s'],extra_hold_s=consume['sim_s']-boundary['sim_s'])
    assert all(x['status']=='completed' for x in ops)
    report=evaluate(p)
    obj=next(x for x in report['objects'] if x['block']=='block1')
    result['held_legacy']=obj['held']
    if len(ops)==2:
        second=ops[1]
        resolve=one(log,'resolve')
        receipt=one(log,'receipt')
        assert resolve['predecessor']==ops[0]['attempt_id']
        assert resolve['command']==receipt['command']
        assert resolve['native']==second['intent']
        assert receipt['attempt']==second['attempt_id']==one(log,'control_before_integration',2)['attempt']
        assert receipt['ns']>=one(log,'encoder_change',2)['ns']>=one(log,'control_before_integration',2)['ns']>=resolve['ns']
        if 'first' in result:
            assert resolve['ns']>=consume['ns'] and resolve['command']==consume['packet']['call']['id']
            assert resolve['delta_m']==updated['proposal']
            assert resolve['delta_m']==second['intent']['translation_m']
        t0=resolve['sim_s']
        t1=receipt['sim_s']
        raw=[r for r in map(json.loads,gzip.open(p/'solve.jsonl.gz')) if r['target']=='block1' and r['solve_s']>=t0]
        assert raw and raw[0]['solve_s']==t0 and all(a['post_s']==b['solve_s'] for a,b in zip(raw,raw[1:]))
        assert raw[-1]['post_s']==w['T2']['t']
        xyz=np.array([r['xyz_m'] for r in raw])
        times=[r['solve_s'] for r in raw]
        stop=times.index(t1)
        actual=(xyz[stop]-xyz[0])*1000
        end=(xyz[-1]-xyz[0])*1000
        forces=np.array([channels(r,[0,0,1]) for r in raw])
        # Signed z reaction and contact reporting are complementary, not ground-truth grip strength.
        pads=[len({tuple(c['geom']) for c in r['contacts'] if c['role']=='hand' and c['force_N'] is not None}) for r in raw]
        last=xyz[-100:]
        result.update(delta_m=resolve['delta_m'],tcp=receipt['measured'],tcp_error=receipt['intent_error'],
                      object_mm=actual.tolist(),object_last_pre_step_mm=end.tolist(),
                      window_samples=len(raw),dual_pad_samples=sum(n==2 for n in pads),
                      upward_without_other_samples=int(((forces[:,0]>0)&(forces[:,1]==0)&(forces[:,2]==0)).sum()),
                      late_span_mm=float(np.linalg.norm(np.ptp(last,axis=0))*1000),
                      z_span_mm=float(np.ptp(xyz[:,2])*1000))
    return result


if __name__=='__main__':
    if not __debug__:raise RuntimeError('enable checks')
    out=Path(os.environ['R04_OUTPUT'])
    for p in map(Path,sys.argv[1:]):
        result=score(p)
        (out/(result['tag']+'.json')).write_text(json.dumps(result,indent=2,allow_nan=False))
        print(p.name,result['tag'],result.get('first',{}).get('proposal'),result.get('delta_m'),
              round(result.get('ready_rel_boundary_ms',0),1),round(result.get('extra_hold_s',0),3),
              np.round(result.get('object_mm',[]),3),result['held_legacy'],result.get('dual_pad_samples'),
              result.get('window_samples'),result['locked'])
