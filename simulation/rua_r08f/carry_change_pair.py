"""F315. Fixed OF309 decisions up to a typed change, new physics and fresh IDs."""
import gzip,io,json,os
from pathlib import Path
from backend import put,uid
from rua_r08m.effects import read,solve,brief
from .carry_change import TEXT,STOP
from .desktop import local_actor,library,load
from .gap_audit import records
from .independent_check import offline
from .cropped_pair import known_components
from .withdraw_check import rebind,remember,compare


def source():
    h,p,get=records('309')
    e,ops=[json.loads(get(k+'.json')) for k in ('events','operations')]
    assert (not h['controller_isolated'] and not h['exception'] and
            h['termination']==e['termination']=='stop' and h['binding']['fixture']=='framed_pair')
    assert all(not o['halted'] and not o.get('execution_unknown') for o in ops)
    assert [o['status'] for o in ops[:5]]==['stopped','completed','stopped','stopped','completed']
    assert [o.get('reason') for o in ops[:5]]==[
        'visual_target_changed',None,'bounded_transport_search_failed','bounded_transport_search_failed',None]
    steps=[a for a in known_components(get,e,ops) if a[0]<=11]
    assert [a[1] for a in steps]==[
        'get_robot_snapshot','get_robot_state','prepare_grasp_preview','execute_grasp_attempt',
        'get_robot_snapshot','prepare_grasp_preview','execute_grasp_attempt',
        'get_robot_snapshot','place_on_support','placement_probes','get_robot_snapshot','placement_probes',
        'place_on_support','get_robot_snapshot','placement_probes','place_on_support']
    assert steps[-1][2]['x_m']==.33 and steps[-1][2]['y_m']==-.02
    return p,get,ops,steps


def matched(s,get):
    old=json.loads(get('stages.json'))[6]
    new=read(s.run/'stages.json')[6]
    assert old['label']==new['label']=='carry' and old['finished_time']==new['finished_time']
    return compare_through(s,get,old,new,new['finished_time'])


def compare_through(s,get,old,new,end):
    # Compare through the last requested integration, not just the initial TCP.
    x=compare(s,get('physics.npz'),dict(old,initial_time=end),dict(new,initial_time=end))
    assert all(x['prefix_exact'].values()) and x['same_start'] and x['same_goal']
    return dict(through_s=end,solves_each=solved_prefix(s,get,end),trace=x)


def solved_prefix(s,get,end):
    counts={}
    with gzip.GzipFile(fileobj=io.BytesIO(get('solve.jsonl.gz'))) as past,gzip.open(s.run/'solve.jsonl.gz') as now:
        for a in map(json.loads,past):
            if a['post_s']>end+1.e-8:
                break
            b=json.loads(next(now))
            assert a.pop('run')!=b.pop('run')==s.run.name
            assert a==b,(a['solve_s'],a['target'])
            counts[a['target']]=counts.get(a['target'],0)+1
    assert len(counts)==2 and set(counts.values())=={round(end*1000)}
    return counts


def run(job):
    p,get,ops,steps=source()
    a=local_actor('samples','event_window','observed','redirect_carry',workspace='coder')
    cfg,api,_,limit=a.setup()
    assert limit is None and cfg==json.loads(get('config.json'))
    library()
    load()
    s=a.sim_class(cfg)
    put(job/'origin.json',dict(job=job.name,run=s.run.name,source=p.name))
    ev=dict(observations=[],requests=[],calls=[],search=[])
    a.started(s)
    def isolated(*x):return offline(*x)
    isolated.preflight=offline
    cell=a.open_native(s,isolated,ev)
    def prepare(i):
        hist=[dict(role='system',content=a.system)]
        cell.prepare(i,dict(tools=api,messages=hist),hist)
        return hist
    def call(i,tool,args):
        trail=[]
        r=cell.rpc(i,uid(),trail,[],tool,args)
        item,=trail
        v=item['result']
        ev['calls'].append(dict(i=i,id=item['id'],tool=tool,args=args,result=v))
        assert r['id']==item['id'] and not cell.owner.isolated and not a.unknown(v)
        return v
    seen={}
    last=None
    try:
        for i,tool,args,was in steps:
            if i!=last:
                prepare(i)
                last=i
            params=rebind(args,seen)
            v=call(i,tool,params)
            assert not s.locked
            if i==11:break
            assert all(was.get(k)==v.get(k) for k in
                       ('status','error','reason','stages','partial','operation_number','halted'))
            if was.get('snapshot_id') or was.get('options'):
                remember(was,v,seen)
            if was.get('attempt_id'):
                assert v['attempt_id']!=was['attempt_id']
                assert s.ops[-1]['actual_after']['sim_time']==ops[v['operation_number']-1]['actual_after']['sim_time']
        assert v['status']=='stopped' and v['reason']==STOP and v['stages']==['carry']
        assert v['partial'] and v['refresh_required'] and not v['halted'] and not s.snap and not s.plans
        stop=dict(stages=v['stages'],reason=v['reason'],operation=v['operation_number'])
        trail=[]
        refused=cell.rpc(i,uid(),trail,[],'get_robot_state',{})
        assert not trail and refused==dict(status='not_started',reason='new_instruction')
        hist=prepare(12)
        assert hist[-1]==dict(role='user',content=TEXT['redirect_carry']) and not cell.channel.has_pending()
        stale=call(12,'placement_probes',dict(snapshot_id=params['snapshot_id'],
            points=[dict(frame='base_xy',x_m=.38,y_m=-.225)]))
        assert stale['error']=='stale_snapshot' and not stale['executed'] and len(s.ops)==5
        fresh=call(12,'get_robot_snapshot',{})
        assert fresh['snapshot_id'] not in seen.values() and fresh['operation_number']==5
        new=dict(snapshot_id=fresh['snapshot_id'],after_operation=5,x_m=.38,y_m=-.225)
        v=call(12,'place_on_support',new)
    finally:
        cell.close()
        put(s.run/'events.json',ev)
        s.close()
    equal=matched(s,get)
    events=[json.loads(x) for x in (s.run/'runtime.jsonl').read_text().splitlines()]
    def one(k):
        item,=[x for x in events if x['event']==k]
        return item
    cue=one('carry_input')
    before=one('carry_interrupted')
    assert one('operator_delivered')['turn']==12
    assert cue['cid']==before['cid'] and cue['operation']==before['operation']==5
    assert cue['slide_command_m']==before['slide_command_m']==.012
    start=read(s.run/'stages.json')[6]['initial_time']
    assert abs(cue['state']['sim_s']-start-cue['period_s'])<1e-8
    groups=solve(s.run)
    def summary(g):
        r=brief(g)
        return {k:r[k] for k in ('xyz_first','xyz_last','net_xy_mm','peak_rise_mm','table_only_tail_s',
                   'tail_drift_from_end_mm','tcp_withdraw_mm','both_sides_off_support_s')}
    first=next(i for i,r in enumerate(groups['block0']) if r['pad_pairs'])
    through=[r for r in groups['block0'] if start-1e-8<=r['t']<equal['through_s']-1e-8]
    return dict(job=job.name,run=s.run.name,code=(job/'code').read_text().strip(),
        source=p.name,matched=equal,model_calls=0,stop=stop,received=cue,boundary=before,
        same_response=refused,old_snapshot=stale,recovery=new,status=v.get('status'),reason=v.get('reason'),
        locked=s.locked,stages=v.get('stages'),carry_solves=len(through),
        both_off_table=sum(r['pad_pairs']==2 and not r['table'] and not r['n_other'] for r in through),
        yellow_from_first_contact=summary(groups['block0'][first:]),blue=summary(groups['block1']),
        scope='Fixed paired decisions. No model. Physics pauses outside integration. '
              'The alternate point is developer-selected. No autonomous replan claim.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF315'
    print(json.dumps(run(job),indent=1,allow_nan=False))
