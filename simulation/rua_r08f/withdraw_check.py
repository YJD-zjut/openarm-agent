"""R08 F105–108, F112–113, F179–184 and F191–200 and F222–231 counterfactual controls. Offline source, *new* guarded body.

Only known original operation identities can qualify. No actor, carry-over
lease, joint-state restoration, privileged action selection or retry.
"""
import json
import os
from pathlib import Path
import sys
import time

from jsonschema import validate
import numpy as np

from backend import put, uid
from rua_r08m.effects import solve, brief, read
from rua_r08m.foundation.retime import produce
from .desktop import library, load, local_actor
from .episode_check import check
from .gap_audit import records
from .independent_check import offline
from .openarm_audit import digest


CASES={'105':('098','steady',False), '106':('098','steady',True),
       '107':('101','unrelated',False), '108':('101','unrelated',True),
       '112':('098','steady','cubic'), '113':('101','unrelated','cubic')}


# Includes stops with no integration and explicitly denied stale attempts.
# These are offline *source* bindings only, not high-level instructions.
ADDITIONAL={'145':'later-unrelated','164':'later-steady'}
for n,source in enumerate(ADDITIONAL):
    for k,method in enumerate((False,True,'cubic')):
        CASES[str(179+n*3+k)]=(source,ADDITIONAL[source],method)


# Consecutive matched-duration controls. OF187 has no event fixture.
for n,source in enumerate(('098','101','145','164','187')):
    case={'098':'steady','101':'unrelated','187':'ordinary'}.get(source,ADDITIONAL.get(source))
    for k,method in enumerate(('uniform','matched')):
        CASES[str(191+n*2+k)]=(source,case,method)


for k,mode in enumerate(('review','balanced')):
    for i,source in enumerate(('098','101','145','164','218')):
        case={'098':'steady','101':'unrelated','218':'reframe'}.get(source,ADDITIONAL.get(source))
        CASES[str(222+i+5*k)]=(source,case,mode)


def tracked_source():
    """Use only completed, reconciled native components. No source code execution."""
    h,d,get=records('218')
    ev=json.loads(get('events.json'))
    ops=json.loads(get('operations.json'))
    check(h['job']=='R08OF218' and h['binding']['fixture']=='reframe' and
          not h['controller_isolated'] and ev['termination']==h['termination']=='safety_stop' and
          [x['status'] for x in ops]==['completed','stopped'] and
          ops[-1]['reason']=='collision_stop' and ops[-1]['stages'][-1]=='withdraw_vertical',
          'unclosed or unknown target')
    trace=list(map(json.loads,get('runtime.jsonl').splitlines()))
    seen=[(r['turn'],r['parent'],r['cid'],r['tool'],r['args']) for r in trace if r['event']=='program_component']
    slots=[(v['i'],v['id'],u['id'],u['tool'],u['result']) for v in ev['calls']
           if v['schema'] and v['tool']=='workspace' for u in v['result']['components']]
    check([x[:4] for x in seen]==[x[:4] for x in slots] and
          [x[3] for x in seen]==['get_robot_snapshot','prepare_grasp_preview','feedback_settings',
                                'execute_grasp_attempt','get_robot_snapshot','place_on_support'] and
          len(set(x[2] for x in seen))==len(seen),'component receipts')
    check([x[4]['attempt_id'] for x in slots if x[4].get('attempt_id')]==[x['attempt_id'] for x in ops]
          and all(not x[4].get('execution_unknown') and not x[4].get('error') for x in slots)
          and all(not x[4].get('partial') and not x[4].get('halted') for x in slots[:-1])
          and slots[-1][4]['reason']=='collision_stop','unverified component')
    return d,get,[(u[0],u[3],u[4],v[4]) for u,v in zip(seen,slots,strict=True)]


def no_motion(previous):
    if previous.get('partial') or previous.get('halted') or previous.get('execution_unknown'):
        return False
    if previous.get('error')=='stale_snapshot':
        return (not previous.get('attempt_id') and
                (previous.get('executed') is False or previous.get('dispatched') is False))
    return (previous.get('reason')=='bounded_transport_search_failed'
            and previous.get('status')=='stopped' and previous.get('partial') is False
            and previous.get('halted') is False and previous.get('refresh_required') is True
            and previous.get('stages')==[] and bool(previous.get('attempt_id')))


def continued_source(tag):
    """Recover the full guarded order. No conversion of rejected IDs to live ones."""
    from .routing import PROFILES,window
    h,d,get=records(tag)
    trial='ordinary' if tag=='187' else ADDITIONAL[tag]
    e=json.loads(get('events.json'))
    ops=json.loads(get('operations.json'))
    check(h['job']=='R08OF'+tag and h['controller_isolated'] is False and
          h['binding']['fixture']==trial and h['binding']['geometry']=='seeded','fixture')
    if tag!='187':
        cfg=json.loads(get('fixture_config.json'))
        check(cfg['case']==PROFILES[trial] and cfg['interval_s']==list(window(trial)),'fixture config')
    failed=tag in ('145','187')
    check(h['termination']==e['termination']==('safety_stop' if failed else 'stop') and
          len(ops)=={'145':4,'164':3,'187':6}[tag],'closed episode')
    check(ops[0]['status']=='completed' and ops[0]['tool']=='execute_grasp_attempt'
          and ops[-1]['tool']=='place_on_support' and
          ops[-1].get('reason')==('collision_stop' if failed else None) and
          ops[-1]['status']==('stopped' if failed else 'completed'),'original result')
    for item in ops[1:-1]:
        a,b=item['actual_before'],item['actual_after']
        check(item['tool']=='place_on_support' and no_motion(item)
              and all(a[k]==b[k] for k in ('joint_state','sim_time','slide_m','tcp_pose')),'changed body')
    rows=[]
    for call in e['calls']:
        i,name,cid,out=(call[k] for k in ('i','tool','id','result'))
        msg=json.loads(get(str(i)+'.response.json'))['choices'][0]['message']
        cmd,=[a['function'] for a in msg['tool_calls'] if a['id']==cid]
        check(call['schema'] and not out.get('execution_unknown') and
              cmd['name']==name and name in ('get_robot_snapshot','prepare_grasp_preview',
              'execute_grasp_attempt','place_on_support','check_placement','placement_probes','get_robot_state'),'command')
        if out.get('error') or out.get('reason')=='bounded_transport_search_failed':
            check(no_motion(out),'unverified refusal')
        elif out.get('attempt_id')!=ops[-1]['attempt_id']:
            check(not out.get('partial') and not out.get('halted') and
                  out.get('status') in (None,'completed'),'unknown precursor')
        rows.append((i,name,json.loads(cmd['arguments']),out))
    check(rows[-1][-1].get('attempt_id')==ops[-1]['attempt_id'] and
          [o['attempt_id'] for o in ops]==[x[-1]['attempt_id'] for x in rows if x[-1].get('attempt_id')],
          'complete order')
    return d,get,rows


def equal_time(n):
    # Compare the original Hermite polynomial at *the same* duration as OTG.
    path,_=produce(n)
    t=np.arange(1,len(path)+1,dtype=np.float64)/len(path)
    return t*t*(3-2*t),dict(source='cubic-duration-control',baseline_ms=n,reference_ms=len(path))


def known_source(tag):
    old,source,get=records(tag)
    check(not old['controller_isolated'] and tag in ('098','101'),'unknown or foreign')
    e=json.loads(get('events.json'))
    ops=json.loads(get('operations.json'))
    check(len(ops)==2 and e['termination']==old['termination'],'unsealed')
    check(json.loads(get('fixture_config.json'))['case']==('steady' if tag=='098' else 'unrelated'),'case')
    check(ops[0]['status']=='completed' and not ops[0]['partial'] and not ops[0]['halted'],'grasp')
    check(ops[1]['status']==('stopped' if tag=='098' else 'completed') and
          ops[1].get('reason')==('collision_stop' if tag=='098' else None),'expected known result')
    rows=[]
    for r in e['calls']:
        i,n,rid=r['i'],r['tool'],r['id']
        y=r['result']
        check(r['schema'] and not y.get('execution_unknown'),'invalid source')
        wire=json.loads(get(str(i)+'.response.json'))['choices'][0]['message']
        cmd,=[a['function'] for a in wire['tool_calls'] if a['id']==rid]
        check(cmd['name']==n,'tool identity')
        rows.append((i,n,json.loads(cmd['arguments']),y))
        if n=='place_on_support':
            break
    check([v[1] for v in rows if v[1]!='get_robot_state']==['get_robot_snapshot',
          'prepare_grasp_preview','execute_grasp_attempt','get_robot_snapshot',
          'check_placement','place_on_support'],'source protocol')
    check(rows[-2][3]['nominal_route_found'] and rows[-2][3]['executed'] is False,'preview')
    check([r['attempt_id'] for r in ops]==[v[3]['attempt_id'] for v in rows if 'attempt_id' in v[3]],'attempt')
    return source,get,rows


def rebind(value,seen):
    out=value.copy()
    for k in ('snapshot_id','preview_id'):
        if k in out:
            out[k]=seen[out[k]]
    return out


def remember(previous,current,seen):
    check(current.get('error')==previous.get('error') is None,'call failed')
    def link(a,b):
        check(a and b and a!=b and seen.get(a,b)==b,'fresh local identifier')
        seen[a]=b
    if 'snapshot_id' in previous:
        link(previous['snapshot_id'],current['snapshot_id'])
    for a,b in zip(previous.get('options',[]),current.get('options',[]),strict=True):
        check(a['yaw_deg']==b['yaw_deg'],'changed proposal')
        link(a['preview_id'],b['preview_id'])


def compare(s,trace,stage,target):
    # Unprivileged trajectory, only compared after the experiment has closed.
    import io
    with np.load(io.BytesIO(trace)) as src,np.load(s.run/'physics.npz') as new:
        n=int((src['time']<=stage['initial_time']+1e-9).sum())
        exact={k:bool(np.array_equal(src[k][:n],new[k][:n])) for k in ('time','qpos','qvel','ctrl')}
        whole={k:bool(np.array_equal(src[k],new[k])) for k in ('time','qpos','qvel','ctrl')}
        return dict(prefix=n,prefix_exact=exact,entire_trace_exact=whole,
                    same_s=stage['initial_time']==target['initial_time'],
                    same_start=stage['initial_tcp']==target['initial_tcp'],
                    same_goal=stage['q_goal']==target['q_goal'] and stage['slide_goal']==target['slide_goal'])


def run(tag):
    check(__debug__,'normal interpreter required')
    original,condition,smooth=CASES[tag]
    extra=original in ADDITIONAL or original=='187'
    tracked=original=='218'
    if tracked:
        source,get,rows=tracked_source()
        policy=local_actor('samples','receipts','seeded',condition,workspace='coder')
    else:
        source,get,rows=continued_source(original) if extra else known_source(original)
        policy=local_actor('samples','journal','seeded',fixture=condition if extra else 'delivery-'+condition)
    base=policy.sim_class
    if smooth in ('review','balanced'):
        from .release_contact import ContactReview
        from .retreat import HandExit
        class Conditioned(ContactReview,base):
            pass
        class Retreat(HandExit,Conditioned):
            pass
        policy.sim_class=Retreat if smooth=='balanced' else Conditioned
    elif smooth in ('uniform','matched'):
        from .axis_timing import CoordinatedExit
        class Paired(CoordinatedExit,base):
            timing_mode=smooth
        policy.sim_class=Paired
    elif smooth:
        class Withdrawal(base):
            def segment_progress(self,label,n):
                if label!='withdraw_vertical':
                    return super().segment_progress(label,n)
                check(self.m.opt.timestep==.001,'timestep')
                return equal_time(n) if smooth=="cubic" else produce(n)
        policy.sim_class=Withdrawal
    cfg,api,_,lim=policy.setup()
    check(cfg==json.loads(get('config.json')) and lim is None,'scene')
    library()
    load()
    job=Path(os.environ['R04_OUTPUT'])
    s=policy.sim_class(cfg)
    print(tag,s.run.name,flush=True)
    events=dict(observations=[],requests=[],calls=[],search=[])
    policy.started(s)
    native=policy.open_native(s,offline,events)
    result=dict(tag=tag,source=source.name,run=s.run.name,developer=True,
                model_calls=0,source_tag=original,ruckig_vertical=smooth is True,case=condition,
                cubic_duration_control=smooth=="cubic")
    if tracked:
        api=policy.methods
    if smooth in ('uniform','matched','review','balanced'):
        result['timing_mode']=smooth
    put(job/'origin.json',result)
    seen={}
    t0=time.monotonic()
    try:
        for i,name,args,previous in rows:
            data=rebind(args,seen)
            if extra:
                from rua_r08m.foundation.native import query_state
                non_moving=no_motion(previous)
                before=query_state(s)
                if previous.get('error')=='stale_snapshot':
                    check(data['snapshot_id']!=s.snap,'stale source would be live')
                elif 'snapshot_id' in data:
                    s.current(data['snapshot_id'])
            tools=policy.tools_for(s,api)
            policy.validate_arguments(s,name,data,tools)
            schema,=[t['function']['parameters'] for t in tools if t['function']['name']==name]
            validate(data,schema)
            call_id=uid()
            t=time.monotonic_ns()
            v=native.invoke(i,call_id,name,data)
            public={k:value for k,value in v.items() if not k.startswith('_')}
            events['calls'].append(dict(i=i,tool=name,id=call_id,args=data,schema=True,
                     start_ns=t,returned_ns=time.monotonic_ns(),result=public))
            print(i,name,v.get('status'),v.get('reason'),s.d.time,flush=True)
            if native.owner.isolated or policy.unknown(v):
                raise RuntimeError('unknown; no continuation')
            if extra and non_moving:
                after=query_state(s)
                check(not s.locked and no_motion(v) and v.get('reason')==previous.get('reason')
                      and v.get('error')==previous.get('error') and before[2:]==after[2:],
                      'refusal changed the body or no longer matches')
                if previous.get('error'):
                    check(before==after,'stale identity mutation')
                else:
                    check(len(s.ops)==before[1]+1==previous['operation_number']==v['operation_number']
                          and after[0] is None,'failed search identity')
                continue
            if s.locked or v.get('halted') or v.get('partial') or name=='place_on_support':
                result.update(last=name,status=v.get('status'),reason=v.get('reason'),
                              halted=v.get('halted'),partial=v.get('partial'))
                break
            remember(previous,v,seen)
            check(v.get('status')==previous.get('status'),'status')
            if name=='check_placement':
                check(v['nominal_route_found']==previous['nominal_route_found'] and
                      v['executed'] is False,'new preview')
            if extra and name=='placement_probes':
                check(v['executed'] is False and [a.get('nominal_clear') for a in v['rows']]==
                      [a.get('nominal_clear') for a in previous['rows']],'probe results')
    except BaseException as exc:
        result['interrupted']=repr(exc)
        raise
    finally:
        native.close()
        result.update(sim_s=s.d.time,elapsed_s=time.monotonic()-t0,
                      locked=s.locked,isolated=native.owner.isolated)
        put(s.run/'events.json',events)
        put(job/'control.json',result)
        s.close()
    stages=read(s.run/'stages.json')
    old=next(p for p in json.loads(get('stages.json')) if p['label']=='withdraw_vertical')
    vertical=next((p for p in stages if p['label']=='withdraw_vertical'),None)
    if vertical:
        result['comparison']=compare(s,get('physics.npz'),old,vertical)
        result['vertical']=vertical
    if smooth in ('review','balanced'):
        contact=sorted(s.run.glob('post-release-*.json'))
        if contact:
            file,=contact
            guard=read(file)
            check(guard['operation']==s.ops[-1]['attempt_id'],'guard identity')
            result['guard']={k:v for k,v in guard.items() if k!='events'}
            result['guard']['first_last']=[x['post_s'] for x in guard['events'][::max(len(guard['events'])-1,1)]]
    result['physical']={}
    for k,g in solve(s.run).items():
        w=[a for a in g if a['t']>=.45-1e-8]
        b=brief(w)
        last=b.pop('end')
        b.pop('first_hand_and_table')
        b['end_contacts']=[last[n] for n in ('pad_pairs','table','n_other')]
        if vertical:
            active=[a for a in w if a['t']>=vertical['initial_time']-1e-9]
            b['pad_contact_steps_from_vertical']=sum(bool(a['pad_pairs']) for a in active)
            b['support_steps_from_vertical']=sum(bool(a['table']) for a in active)
            if 'guard' in result and active:
                diff=np.subtract([a['xyz'] for a in active],active[0]['xyz'])*1000
                b['peak_from_vertical_mm']=float(np.max(np.linalg.norm(diff,axis=1)))
                b['end_from_vertical_mm']=float(np.linalg.norm(diff[-1]))
                b['air_steps_from_vertical']=sum(not a['table'] for a in active)
                b['withdraw_from_vertical_mm']=float(1000*np.linalg.norm(
                    np.subtract(active[-1]['tcp'],active[0]['tcp'])))
        result['physical'][k]=b
    result['release_stages']=[p['label'] for p in stages]
    put(job/'effects.json',result)
    print('finished',result.get('status'),s.run.name,flush=True)


def seal(tag):
    job=Path('runs/r08-jobs/R08OF'+tag)
    check((job/'exit').read_text().strip()=='0','job')
    data=read(job/'effects.json')
    check(data['tag']==tag and tag in CASES,'job label')
    run=Path('runs')/data['run']
    data['code']=(job/'code').read_text().strip()
    data['job']=job.name
    data['start']=(job/'start').read_text().strip()
    data['end']=(job/'end').read_text().strip()
    dest=Path(__file__).parent/('F'+tag)
    dest.mkdir()
    put(dest/'report.json',data)
    files=sorted(p for base in [job,run] for p in base.rglob('*') if p.is_file())
    (dest/'originals.sha256').write_text(''.join(f'{digest(p)}  {p}\n' for p in files))
    comp=data.get('comparison',{})
    b=data['physical']['block0']
    print(tag,data.get('status'),data.get('reason'),comp.get('prefix_exact'),comp.get('same_goal'),
          comp.get('entire_trace_exact'),b['table_only_tail_s'],b['tcp_withdraw_mm'],
          b.get('pad_contact_steps_from_vertical'))


if __name__=='__main__':
    {'run':run,'seal':seal}[sys.argv[1]](sys.argv[2])
