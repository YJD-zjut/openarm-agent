"""S019 actual refusal and recovery, and archived pad separation on six runs."""
from xml.etree import ElementTree
from math import dist
import json
import numpy as np
import mujoco
from .contrast14 import load, OUT
from .delivery16 import inspect


def gaps(data):
    root=ElementTree.fromstring(data['content'][data['run']+'/actual.xml'])
    bodies=list(root.find('worldbody').iter('body'))
    target=bodies[18].findall('geom')
    half=np.fromstring(target[0].get('size'),sep=' ')
    assert all(g.get('type')=='box' and g.get('pos')=='0 0 0' and g.get('quat')=='1 0 0 0'
               and g.get('size')==target[0].get('size') for g in target)
    pads=[bodies[i-1].find('geom') for i in (15,17)]
    assert all(g.get('type')=='box' and 'pad_collision' in g.get('name') for g in pads)
    radius=np.array([np.linalg.norm(np.fromstring(g.get('size'),sep=' ')) for g in pads])
    result=[]
    for op in data['ops']:
        if op['action']!='close':continue
        a=[p for p in data['points'] if p['key'][0]==op['receipt']['execution']]
        assert len(a)==op['receipt']['steps']*25+1
        bounds=[];vertical=[]
        for p in a:
            obj=p['objects']['19']
            rot=np.empty(9)
            mujoco.mju_quat2Mat(rot,np.array(obj['quat']))
            R=rot.reshape(3,3)
            rel=np.array(p['pads'])-obj['xyz']
            local=rel@R
            nearest=np.clip(local,-half,half)@R.T
            bounds.append(np.linalg.norm(rel-nearest,axis=1)-radius)
            vertical.append(rel[:,2]-np.abs(R[2])@half-radius)
        result.append(dict(samples=len(a),target_samples=sum(any(f[1]==19 for f in x['fingers']) for x in a),
            min_bound_mm=float(np.min(bounds)*1000),min_vertical_above_mm=float(np.min(vertical)*1000)))
    return result


def main():
    cases={n:gaps(load('R06S0'+str(n))) for n in range(14,20)}
    print(cases,flush=True)
    data=load('R06S019')
    frames=inspect(19)
    raw=data['content']
    def get(i,ext):
        return json.loads(raw[data['run']+'/'+str(i)+'.'+ext])
    def call(i):
        c,=get(i,'response')['choices'][0]['message']['tool_calls']
        echo,=[m for m in get(i+1,'wire')['messages'] if m.get('tool_call_id')==c['id']]
        return dict(turn=i,tool=c['function']['name'],args=json.loads(c['function']['arguments']),reply=json.loads(echo['content']))
    notes=[call(i) for i in (6,19)]
    assert [s['reply']['saved']['revision'] for s in notes]==[1,2]
    assert all(s['args']['key']=='transport' and s['reply']['saved']['value']==s['args']['value'] for s in notes)
    refused,lower,opened=map(call,(29,30,31))
    assert refused['args']==opened['args'] and refused['reply']['status']=='not_started'
    assert refused['reply']['reason']=='release_support_unconfirmed'
    assert lower['tool']=='lower_until_support' and lower['reply']['body']['contact_checks']['supported']
    ops=data['ops'];log=data['log']
    assert not log[-1]['locked'] and not log[-1]['unknown']
    dispatch=[e for e in log if e['kind']=='dispatch']
    assert [(e['execution'],e['cmd']) for e in dispatch]==[(o['receipt']['execution'],o['cmd']) for o in ops[1:]]
    assert all(o['receipt']['status']=='segment_finished' for o in ops)
    assert sum(o['action']=='release' for o in ops)==1
    assert [o['receipt']['execution'] for o in ops[-3:-1]]==[lower['reply']['execution'],opened['reply']['execution']]
    p=data['points']
    end=[x for x in p if x['terminal']]
    assert [x['key'][0] for x in end]==[o['receipt']['execution'] for o in ops]
    assert not any(x['error'] for x in p)
    def obj(x):return x['objects']['19']
    def pos(x):return obj(x)['xyz']
    assert not obj(end[-4])['links'] and 1 in obj(end[-3])['links']
    held=[x for x in p if not obj(x)['links'] and {int(g>=16) for g,b,ok in x['fingers'] if b==19 and ok}=={0,1}]
    z0=pos(end[0])[2]
    first=next(x for x in held if pos(x)[2]-z0>.03)
    tail=[]
    for x in reversed(p):
        if x['fingers'] or 1 not in obj(x)['links']:break
        tail.append(x)
    assert tail[-1]['time']<=end[-2]['time']
    report=dict(gaps=cases,integrity=data['integrity'],turns=len(frames),
        main_tokens=sum(get(i,'response')['usage']['total_tokens'] for i in range(1,len(frames)+1)),
        side_tokens=get('r06-opinion/1','response')['usage']['total_tokens'],notes=notes,
        recovery=[refused,lower,opened],steps=ops[-1]['end'],dispatch=len(dispatch),
        commanded_z_mm=[o['cmd']['xyz'][2]*1000 for o in ops[-4:-2]],
        measured_tcp_z_mm=[x['tcp'][2]*1000 for x in end[-4:-2]],
        clearance_mm=[obj(x)['clearance']*1000 for x in end[-4:-2]],
        lift_mm=max(pos(x)[2]-z0 for x in held)*1000,
        after_high_y_mm=1000*(pos(p[-1])[1]-pos(first)[1]),
        table_tail_s=p[-1]['time']-tail[-1]['time'],
        drift_mm=max(dist(pos(x),pos(p[-1])) for x in tail)*1000,
        withdrawal_mm=1000*dist(tail[-1]['tcp'],p[-1]['tcp']),
        withdrawal_after_open_mm=1000*dist(end[-2]['tcp'],p[-1]['tcp']))
    (OUT/'result.json').write_text(json.dumps(report,indent=2))
    print({k:v for k,v in report.items() if k not in ('notes','recovery','gaps')})

if __name__=='__main__':main()
