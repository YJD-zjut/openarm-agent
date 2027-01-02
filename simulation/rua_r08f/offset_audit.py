"""Rebuild depth and compare every pre-impact integration to the offset source."""
import json,sys
from types import SimpleNamespace
from .landing_archive import inputs
from .landing_audit import observed
from .landing_depth import observation
from .carry_change_pair import compare_through


def checked(label):
    prior,p,old=inputs('F366')
    trial,path,get=inputs(label)
    assert prior['run']!=trial['run'] and prior['xy']==trial['xy']
    assert trial['impulse_ticks'] in (35,135)
    rt=list(map(json.loads,get('runtime.jsonl').splitlines()))
    assert rt[-1]['event']=='scheduler_closed' and not rt[-1]['unfinished'] and not rt[-1]['isolated']
    abandoned=[v for v in rt if v['event']=='idle_unfinished']
    assert all(z['reason']=='session_close' and z['ticks']==0 for z in abandoned)
    v,=observed(path,rt,area=True,history=True,report_tracks=True,depth=True)
    cmd=json.loads(get('events.json'))['calls'][-1]['result']
    assert cmd['reason']==v['reason'] and v['stages']==['carry'] and not v['locked']
    if v.get('stopped_s'):
        a=v['samples'][-1]
        assert a['partial_depth'] and observation(a)==cmd['landing_observation']
        assert a['transfer']['previous']==v['samples'][-2]['evidence_id']
    elif 'landing_observation' in cmd:
        raise ValueError('unbound receipt')
    prev=json.loads(old('stages.json'))[-1]
    cur=json.loads(get('stages.json'))[-1]
    assert prev['label']==cur['label']=='carry'
    assert prev['initial_time']==cur['initial_time'] and prev['finished_time']==cur['finished_time']
    end=prev['finished_time'] if trial['impulse_ticks']==135 else prev['initial_time']+.035
    match=compare_through(SimpleNamespace(run=path),old,prev,cur,end)
    return dict(trial=label,run=path.name,compared_to=p.name,paired=match,
                evidence=v,public_notice=cmd.get('landing_observation'),
                idle_close=abandoned,scope='Development only. Same settling boundary in both conditions.')


if __name__=='__main__':
    assert __debug__ and len(sys.argv)==2
    print(json.dumps(checked(sys.argv[1]),allow_nan=False,indent=1))
