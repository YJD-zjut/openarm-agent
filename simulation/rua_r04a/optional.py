"""Voluntary capture requested with a snapshot. No implicit camera choice or replacement."""
from rua_r04a.close_contract import BoundClose
from rua_r04a.free import Study


class OptionalCapture(BoundClose,Study):
    def setup(self):
        cfg,tools,goal,budget=super().setup()
        f,=[t['function'] for t in tools if t['function']['name']=='get_robot_snapshot']
        f['parameters'].setdefault('properties',{})['record_views']=dict(
            type='array',minItems=1,uniqueItems=True,items=dict(type='string',enum=['d415','d435']),
            description='可选，同步开始指定相机持续采样。已有订阅时保留原订阅，换视角用watch_camera。')
        f['description']+=' 默认仅单时刻。可选record_views从此刻起每0.25仿真秒记录运动期原图，返回引用供read_watch、read_watch_images或read_recorded_region。'
        return cfg,tools,goal,budget

    def call(self,s,n,a,ev):
        if n!='get_robot_snapshot' or 'record_views' not in a:
            return super().call(s,n,a,ev)
        payload=dict(a)
        views=payload.pop('record_views')
        r=super().call(s,n,payload,ev)
        if r.get('error') or not r.get('snapshot_id'):return r
        if s.stream is not None:
            return dict(r,recording=dict(started=False,reason='existing_subscription_preserved',
                     reference=s.stream.reference,views=list(s.watch_views)))
        return dict(r,recording=dict(started=True,**s.watch_cameras(views,r['snapshot_id'])))


if __name__=='__main__':
    import sys
    from rua_r04a.free import Service
    from study import run
    tag,condition,gpu=sys.argv[1:]
    print(run(tag,model=Service(262144,port=18540+int(gpu),thinking=True,timeout=None),
              experiment=OptionalCapture(condition),effort='high',limit=None))
