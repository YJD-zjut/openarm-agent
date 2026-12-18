"""Privileged, after run only. Separate last decision boundary from the passive window."""
import json
import shutil
import tempfile
import sys
from pathlib import Path
import numpy as np
from evaluate import evaluate
from rua_e.tasks import grade

def read(p):
    return json.loads(p.read_bytes())

def result(p):
    cfg=read(p/'config.json')
    case,goal=cfg['case'].split('-')
    ops=read(p/'operations.json')
    contacts=read(p/'contacts.json')
    with np.load(p/'physics.npz') as z:
        trace=dict(z)
    assert len(trace['time'])==len(contacts) and np.all(np.diff(trace['time'])>0)
    def score(end):
        with tempfile.TemporaryDirectory() as root:
            tmp=Path(root)
            for f in ['operations','config','layout','stages']:
                shutil.copyfile(p/(f+'.json'),tmp/(f+'.json'))
            (tmp/'contacts.json').write_text(json.dumps(contacts[:end]))
            np.savez(tmp/'physics.npz',**{k:v[:end] for k,v in trace.items()})
            return grade(case,goal,cfg,evaluate(tmp))
    summary=dict(run=p.name,case=case,goal=goal,
                 operations=[{k:op.get(k) for k in ['tool','status','reason','partial','halted','stages']} for op in ops])
    layout=read(p/'layout.json')
    summary['settled_xyz_m']={k:trace['qpos'][44,j:j+3].tolist() for k,j in layout.items()}
    summary['last']=score(len(contacts))
    if (p/'fixed.json').exists():
        summary['condition']='fixed'
        assert summary['last']==read(p/'grade.json')
        return summary
    window=read(p/'window.json')
    assert window['T2']['sample']==len(contacts)
    summary.update(condition='autonomous',T1=score(window['T1']['sample']),
                   interrupted=window['interrupted'],passive_s=window['T2']['t']-window['T1']['t'])
    ev=read(p/'events.json')
    history=read(p/'history.json')
    summary.update(termination=ev['termination'],wall_s=ev['wall_s'],
                   tokens=sum((v.get('usage') or {}).get('total_tokens',0) for v in ev['requests']),
                   requests=len(ev['requests']),tool_calls=[v['tool'] for v in ev['calls']],
                   final=history[-1].get('content') if history[-1]['role']=='assistant' and not history[-1].get('tool_calls') else None)
    summary['frames']=[]
    for v in ev['observations']:
        sid=v['snapshot_id']
        body=read(p/(sid+'.body.json'))['measurement']
        obs=read(p/(sid+'.json'))
        assert body['state_id']==sid==obs['snapshot_id'] and body['time_s']==obs['sim_time']
        assert all(f['sim_time']==body['time_s'] for f in obs['frames'].values())
        assert body['tcp_m']==[r[3] for r in obs['tcp_pose']['T_base_tcp'][:3]]
        assert body['joints']==obs['joint_state']
        summary['frames'].append(dict(snapshot=sid,time=body['time_s'],tcp_m=body['tcp_m'],
                                      velocity=body['velocity_m_s'],after=v['after_operation']))
    return summary

if __name__=='__main__':
    print(json.dumps([result(Path(p)) for p in sys.argv[1:]],ensure_ascii=False,indent=2))
