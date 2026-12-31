"""Isolated developer witness. Original OF042 prefix, separate physical accounting.

No request generation. All motions use Native, regenerated identities, original guards.
Source IDs are never submitted to this instance. Strict equality of measured prefix.
"""
from pathlib import Path
import os,json,sys,time
import numpy as np
from jsonschema import validate
from backend import put, uid
from rua_r08m.effects import solve,brief,read
from .desktop import library,load,local_actor
from .table_reference import IndependentPlane
from .openarm_audit import digest

HERE=Path(__file__).resolve().parent
XY=(.28,-.20) # Developer comparison ONLY. Published west_control first target.


def offline(*a):
    raise RuntimeError('No model in this control')


def checked(folder):
    r=read(HERE/'OF042/report.json')
    assert r['run']==folder.name and not r['controller_isolated']
    sha={k:h for h,k in (v.split('  ',1) for v in (HERE/'OF042/originals.sha256').read_text().splitlines())}
    for f in [folder/'events.json',folder/'operations.json',folder/'physics.npz',folder/'config.json',
              *[folder/f'{i}.response.json' for i in range(12)]]:
        assert digest(f)==sha[str(f)]
    ops=read(folder/'operations.json')
    assert all(not o['partial'] and not o['halted'] and o['status'] in ('completed','stopped') for o in ops)
    assert [o['status'] for o in ops[:3]]==['completed']*3
    assert not any(v.get('result',{}).get('execution_unknown') for v in read(folder/'events.json')['calls'])
    return ops


def run(tag,profile):
    if profile not in ('original','measured') or not __debug__:
        raise ValueError(profile)
    source=Path('runs')/read(HERE/'OF042/report.json')['run']
    old=checked(source)
    job=Path(os.environ['R04_OUTPUT'])
    policy=local_actor('samples','archive','bound')
    if profile=='measured':
        class Body(IndependentPlane,policy.sim_class):
            pass
        policy.sim_class=Body
    cfg,api,_,limit=policy.setup()
    assert read(source/'config.json')==cfg and limit is None
    assert 'ContactClock' not in [c.__name__ for c in policy.sim_class.__mro__]
    library()
    load()
    s=policy.sim_class(cfg)
    print(tag,s.run.name,flush=True)
    events=dict(observations=[],requests=[],calls=[],search=[])
    policy.started(s)
    native=policy.open_native(s,offline,events)
    journal=dict(run=s.run.name,tag=tag,source=source.name,comparison=list(XY),developer=True,
                 profile=profile,model_calls=0,source_turns=list(range(12)),task_score=None)
    put(job/'origin.json',journal)
    def ask(n,args):
        tools=policy.tools_for(s,api)
        policy.validate_arguments(s,n,args,tools)
        schema,=[t['function']['parameters'] for t in tools if t['function']['name']==n]
        validate(args,schema)
        t=time.monotonic_ns()
        i=len(events['calls'])
        call_id=uid()
        result=native.invoke(i,call_id,n,args)
        v={k:y for k,y in result.items() if not k.startswith('_')}
        events['calls'].append(dict(i=i,id=call_id,tool=n,args=args,result=v,schema=True,
                                    start_ns=t,returned_ns=time.monotonic_ns()))
        print(n,v.get('status'),v.get('reason') or v.get('error'),s.d.time,flush=True)
        if native.owner.isolated or policy.unknown(v) or s.locked or v.get('partial'):
            raise RuntimeError('protected')
        return v
    start=time.monotonic()
    try:
        keys={}
        for c in read(source/'events.json')['calls']:
            i,n,r=c['i'],c['tool'],c['result']
            if i>11:
                break
            wire=read(source/f'{i}.response.json')['choices'][0]['message']
            item,=[v['function'] for v in wire['tool_calls'] if v['id']==c['id']]
            assert item['name']==n
            a=json.loads(item['arguments'])
            for name in ('snapshot_id','contact_ref','plan_id'):
                if name in a:
                    a[name]=keys[a[name]]
            v=ask(n,a)
            for name in ('snapshot_id','contact_ref','plan_id'):
                if r.get(name):
                    assert v[name]!=r[name]
                    if r[name] in keys:
                        assert keys[r[name]]==v[name]
                    keys[r[name]]=v[name]
            assert v.get('status')==r.get('status') and v.get('error')==r.get('error')
        assert len(s.ops)==3 and not s.locked and s.snap
        assert old[3]['actual_before']['sim_time']==s.d.time
        assert s.get_robot_state()['joint_state']==old[3]['actual_before']['joint_state']
        with np.load(source/'physics.npz') as src:
            assert len(s.trace)==np.count_nonzero(src['time']<=s.d.time+1e-8)
            for i,(t,q,v,u,_) in enumerate(s.trace):
                assert t==src['time'][i]
                for x,k in zip((q,v,u),('qpos','qvel','ctrl'),strict=True):
                    assert np.array_equal(x,src[k][i]),(i,k)
        journal.update(prefix_rows=len(s.trace),prefix_s=s.d.time)
        xy=dict(x_m=XY[0],y_m=XY[1],snapshot_id=s.snap)
        start_query=s.d.time
        info=ask('check_placement',xy)
        assert start_query==s.d.time and info['executed'] is False
        journal.update(preview=info['nominal_route_found'],waypoint=info['geometry']['high_low_tcp_z'])
        if info['nominal_route_found']:
            got=ask('place_on_support',dict(xy,after_operation=len(s.ops)))
            journal['return_status']=got['status']
            journal['reason']=got.get('reason')
            if got['status']=='completed':
                ask('get_robot_snapshot',{})
        else:
            journal['return_status']='not_dispatched'
    except BaseException as exc:
        journal.update(exception=repr(exc),stop='no further commands')
        raise
    finally:
        native.close()
        put(s.run/'events.json',events)
        journal.update(wall_s=time.monotonic()-start,sim_s=s.d.time,locked=s.locked,isolated=native.owner.isolated)
        put(job/'control.json',journal)
        s.close()
        # Post hoc only, independent from planning and dispatch.
        g=solve(s.run)
        journal['physical']={}
        for k,rows in g.items():
            b=brief([a for a in rows if a['t']>=.45-1e-8])
            last=b.pop('end')
            b.pop('first_hand_and_table')
            b['end_contacts']=[last[n] for n in ('pad_pairs','table','n_other')]
            journal['physical'][k]=b
        journal['phases']=[dict(label=a['label'],plane=a.get('plane_reference'),
                                end_s=a.get('finished_time')) for a in s.stages]
        put(job/'effects.json',journal)
        print('finished',journal.get('return_status'),s.run.name,flush=True)


if __name__=='__main__':
    run(*sys.argv[1:])
