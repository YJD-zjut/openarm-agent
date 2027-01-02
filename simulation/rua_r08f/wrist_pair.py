"""F306. New OF304 scene, original known prefix. Request the existing extra view."""
from pathlib import Path
import os,io,gzip,json
import numpy as np
from backend import put,uid
from rua_r08m.effects import solve,brief,read
from .desktop import local_actor,library,load
from .independent_check import offline
from .withdraw_check import compare,remember,rebind
from .cropped_pair import source,frame
from .liftoff_audit import intervals


def paired(s,get):
    a=json.loads(get('stages.json'))[2]
    stages=read(s.run/'stages.json')
    b=stages[2]
    stats=compare(s,get('physics.npz'),a,b)
    assert all(stats['prefix_exact'].values()) and stats['same_start'] and stats['same_goal']
    assert a['label']==b['label']=='approach' and a['finished_time']==b['finished_time']
    count={}
    with gzip.GzipFile(fileobj=io.BytesIO(get('solve.jsonl.gz'))) as old,gzip.open(s.run/'solve.jsonl.gz') as new:
        for u in map(json.loads,old):
            if u['post_s']>b['finished_time']+1.e-8:break
            v=json.loads(next(new))
            assert u.pop('run')!=v.pop('run')==s.run.name
            assert u==v,(u['solve_s'],u['target'])
            count[u['target']]=count.get(u['target'],0)+1
    with gzip.open(s.run/'solve.jsonl.gz') as f:
        pairs=intervals(stages,map(json.loads,f),s.m)
    return dict(same_until_s=b['finished_time'],solves_per_object=count,trace=stats,
                stages=[v['label'] for v in stages],lifts=pairs)


def run(job):
    p,get,ops,seq=source()
    seq=seq[:10]
    assert [r[0] for r in seq]==list(range(10)) and [r[1] for r in seq]==[
        'get_robot_snapshot','prepare_grasp_preview','prepare_grasp_preview','execute_grasp_attempt',
        'get_robot_snapshot','check_motion','execute_robot_action','get_robot_snapshot',
        'prepare_grasp_preview','execute_grasp_attempt']
    old,=seq[8][3]['options']
    assert old['preview_id']==seq[9][2]['preview_id'] and not old['extra_inspection_move']
    actor=local_actor('samples','event_window','clearance','framed_pair',workspace='coder')
    cfg,api,_,lim=actor.setup()
    assert cfg==json.loads(get('config.json')) and lim is None
    library()
    load()
    s=actor.sim_class(cfg)
    put(job/'origin.json',dict(source=p.name,job=job.name,run=s.run.name))
    events=dict(observations=[],requests=[],calls=[],search=[])
    actor.started(s)
    def isolated(*args):return offline(*args)
    isolated.preflight=offline
    native=actor.open_native(s,isolated,events)
    seen={}
    candidate=None
    try:
        for i,name,args,was in seq:
            # Drain the early visual brake. This is a fresh body with its
            # own renderings, action receipts and operation numbers.
            hist=[dict(role='system',content=actor.system)]
            native.prepare(i,dict(tools=api,messages=hist),hist)
            a=rebind(args,seen)
            if i==8:
                assert 'fit_wrist' not in a
                a['fit_wrist']=True
            items=[]
            native.rpc(i,uid(),items,[],name,a)
            item,=items
            v=item['result']
            events['calls'].append(dict(i=i,id=item['id'],tool=name,args=a,result=v))
            assert not native.owner.isolated and not actor.unknown(v)
            if i==9:break
            assert not s.locked and all(v.get(k)==was.get(k) for k in
                ('status','reason','halted','partial','operation_number','stages'))
            if i==8:
                opt=[o for o in v.get('options',[]) if o['yaw_deg']==old['yaw_deg']
                     and o['extra_inspection_move'] and o['projected_border_px']>0]
                if len(opt)!=1:break
                candidate,=opt
                assert candidate['preview_id']!=old['preview_id']
                seen[old['preview_id']]=candidate['preview_id']
            elif v.get('snapshot_id') or v.get('options'):
                remember(was,v,seen)
            if was.get('attempt_id'):
                assert was['attempt_id']!=v['attempt_id']
                prior=ops[v['operation_number']-1]
                assert s.ops[-1]['actual_after']['sim_time']==prior['actual_after']['sim_time']
    finally:
        native.close()
        put(s.run/'events.json',events)
        s.close()
    test=paired(s,get) if len(s.ops)>2 else None
    actual=solve(s.run)
    align=s.ops[-1].get('alignment') or {}
    sid=align.get('snapshot_id')
    eye=None
    if sid:
        images,_=frame(lambda k:(s.run/k).read_bytes(),sid)
        chosen=align['estimate']['d435']
        assert chosen is None or chosen in images and not chosen['edge']
        eye=dict(snapshot_id=sid,matched=chosen,borders=[o['edge'] for o in images])
    return dict(job=job.name,run=s.run.name,code=(job/'code').read_text().strip(),
          source=p.name,model_calls=0,prior=old,alternate=candidate,comparison=test,
          wrist=eye,status=v.get('status'),reason=v.get('reason'),locked=s.locked,
          physical={k:brief([a for a in rows if a['t']>=.45-1.e-8]) for k,rows in actual.items()},
          scope='Fixed matched developer prefix. Only the original optional wrist inspection '
                'changes at preview. No placement, release or autonomous policy claim.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF306'
    print(json.dumps(run(job),indent=1,allow_nan=False))
