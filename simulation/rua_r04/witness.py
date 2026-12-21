"""Registered developer fixture on the historical general grasp/place chain."""
from jsonschema import validate
from backend import put
from rua_r04.live import Active
from timing04 import follow


def developer(experiment=Active):
    e=experiment('E05','place')
    cfg,tools,_,_=e.setup()
    schema={t['function']['name']:t['function']['parameters'] for t in tools}
    s=e.sim_class(cfg)
    print('developer',s.run.name)
    ev=dict(observations=[],calls=[],search=[])
    def call(n,**a):
        validate(a,schema[n])
        r=e.call(s,n,a,ev)
        ev['calls'].append(dict(tool=n,args=a,result=r))
        print(n,r.get('status'),r.get('error'),s.d.time, len(s.ops))
        if s.locked or (n in e.writes and r.get('status')!='completed'):
            raise RuntimeError('not confirmed')
        return r
    try:
        call('get_robot_snapshot')
        w=call('watch_pixel',snapshot_id=s.snap,camera='d415',pixel=[517,245],views=['d415','d435'])
        ref=w['reference']
        p=call('prepare_grasp_preview',snapshot_id=s.snap,view='d415',index=1)['options'][0]
        call('execute_grasp_attempt',preview_id=p['preview_id'],after_operation=0)
        call('read_watch',reference=ref)
        call('get_robot_snapshot')
        call('place_on_support',snapshot_id=s.snap,after_operation=1,x_m=.30,y_m=-.09)
        call('get_robot_snapshot')
        call('read_watch',reference=ref)
        stream=s.stream
        s.stream=None  # exclude evaluation-only wait
        put(s.run/'watch.json',stream.read(s.d.time))
        print('observed',len(stream.log),s.sample_ns)
        follow(s)
    finally:
        put(s.run/'developer.json',ev)
        s.close()


if __name__=='__main__':developer()
