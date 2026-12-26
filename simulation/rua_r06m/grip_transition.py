"""Independent offline cross-section of existing Panda contact transitions."""
from collections import Counter,defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
from xml.etree import ElementTree
import numpy as np
from scipy.spatial.transform import Rotation

out=Path(os.environ['R04_OUTPUT'])
def lines(path):
    with path.open('rb') as f:
        for line in f:
            yield json.loads(line)

def fingers(row):
    return sorted({g for g,b,valid in row['fingers'] if valid and b==19})

def opposed(row):
    return {(g-14)//2 for g in fingers(row)}=={0,1}

def pos(x):
    return np.asarray(x['objects']['19']['xyz'])

def delta_local(x,point):
    rot=Rotation.from_quat(np.roll(x['objects']['19']['quat'],-1))
    return (rot.inv().apply(np.subtract(point,pos(x)))*1000).tolist()

def proof(n,pack):
    tag='R06S%03d'%n
    p,=(out.parent/('I01-R06PACK'+pack)/tag).glob('?'*32)
    xml=p/'actual.xml'
    body=list(ElementTree.parse(xml).find('worldbody').iter('body'))
    assert [body[i-1].get('name') for i in range(14,18)]==[
        'gripper0_leftfinger','gripper0_finger_joint1_tip','gripper0_rightfinger','gripper0_finger_joint2_tip']
    names={i: [g.get('name') for g in body[i-1].findall('geom')] for i in range(14,18)}
    assert all(any('pad_collision' in name for name in names[i]) for i in (15,17))
    obj,=[g for g in body[18].findall('geom') if g.get('group')=='0']
    assert obj.get('type')=='box' and obj.get('pos')=='0 0 0' and obj.get('quat')=='1 0 0 0'
    half=np.fromstring(obj.get('size'),sep=' ')*1000
    ops=list(lines(p/'control/audit.jsonl'))
    segments=defaultdict(list)
    for x in lines(p/'evaluation/a11.jsonl'):
        segments[x['key'][0]].append(x)
    assert list(segments)==[a['receipt']['execution'] for a in ops]
    result=dict(run=p.name,body_geom=names,half_mm=half.tolist(),closes=[])
    for i,a in enumerate(ops):
        key=a['receipt']['execution']
        seg=segments[key]
        assert len(seg)==25*(a['end']-a['start'])+1 and seg[-1]['terminal']
        if a['action']!='close':continue
        f=seg[-1]
        closing=dict(execution=key,end_step=a['end'],terminal_finger_bodies=fingers(f),
                     opposed_samples=sum(map(opposed,seg)),sample_count=len(seg),
                     terminal_tcp_local_mm=delta_local(f,f['tcp']),
                     terminal_table=1 in f['objects']['19']['links'])
        result['closes'].append(closing)
        if i+1>=len(ops):continue
        after=ops[i+1]
        rows=segments[after['receipt']['execution']]
        closing.update(next_action=after['action'],next_status=after['receipt']['status'],
                       next_samples=len(rows),next_paired=sum(map(opposed,rows)),
                       next_final_fingers=fingers(rows[-1]),
                       next_always_table=all(1 in r['objects']['19']['links'] for r in rows),
                       next_max_rise_mm=float(max(pos(r)[2]-pos(f)[2] for r in rows)*1000))
    print(tag,[(x['terminal_finger_bodies'],x.get('next_action'),round(x.get('next_max_rise_mm',0),1)) for x in result['closes']])
    if n!=9:return result
    ledger,=p.glob('?'*32+'.jsonl')
    e=list(lines(ledger))
    rec=ops[-1]['receipt']
    assert e[-1]['unknown'] and e[-1]['locked'] and rec['status']=='unknown'
    dispatch=[t for t in e if t['kind']=='dispatch']
    assert [r['execution'] for r in dispatch]==[a['receipt']['execution'] for a in ops[1:]]
    assert all(d['cmd']==op['cmd'] for d,op in zip(dispatch,ops[1:],strict=True))
    ack,=[t for t in e if t['kind']=='unverified_ack']
    assert ack['execution']==rec['execution'] and not any(t['kind']=='dispatch' for t in e[e.index(ack):])
    events=list(lines(p/'clock.jsonl'))
    spend=0
    tools=[]
    pre=[t for t in e if t['kind']=='preflight']
    delivery={t['wire']:t for t in e if t['kind']=='delivery'}
    offered=[]
    for t in pre:
        i=t['turn']
        raw=(p/f'{i}.wire').read_bytes()
        assert sha256(raw).hexdigest()==t['wire'] and delivery[t['wire']]['accepted_response']
        wire=json.loads(raw)
        if any(x['function']['name']=='monitor_next_move' for x in wire['tools']):offered.append(i)
        reply=json.loads((p/f'{i}.response').read_bytes())
        spend+=reply['usage']['total_tokens']
        msg=reply['choices'][0]['message']
        tools.extend(x['function']['name'] for x in msg.get('tool_calls') or [])
    surface=json.loads(next(m['content'] for m in json.loads((p/'2.wire').read_bytes())['messages'] if m['role']=='tool'))
    start=segments['init'][-1]
    point=surface['world_m']
    carry=segments[rec['execution']]
    lost=next(x for x in carry if not opposed(x))
    assert lost['index']==rec['first']['sample']
    result.update(surface=surface['query'],point_local_mm=delta_local(start,point),point_world_m=point,
                  approach_xy_minus_point_mm=(1000*(np.array(ops[1]['cmd']['xyz'])[:2]-point[:2])).tolist(),
                  transitions=[dict(index=x['index'],ms=1000*(x['time']-carry[0]['time']),fingers=fingers(x))
                               for i,x in enumerate(carry) if not i or fingers(x)!=fingers(carry[i-1])],
                  receipt=rec,monitor_turns=offered,tool_counts=Counter(tools),
                  clock_changes=[t for t in events if 'renderer' in t['kind']],
                  last_clock=events[-1]['kind'],clock_step=events[-1]['step'],
                  main=[len(pre),spend],side=json.loads((p/'r06-opinion/1.response').read_bytes())['usage']['total_tokens'],
                  final=msg['content'])
    return result

if __name__=='__main__':
    data={n:proof(n,pack) for n,pack in enumerate(['34','34','56','56','7','8','9'],3)}
    (out/'episodes.json').write_text(json.dumps(data,indent=2))
