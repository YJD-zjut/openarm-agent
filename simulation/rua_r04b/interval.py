"""Interval evidence task. No implicit stream, target, event, ROI or tool choice."""
import sys
from rua_r04b.decision import Policy,Service,run,task

class Interval(Policy):
    def setup(self):
        cfg,api,_,budget=super().setup()
        goal=('请给出最初蓝色方块在仿真第1至5秒内的外观记录，报告有时间依据的中途情况和变化，区分未观测区间。'
              '同时，'+task(self.key,self.goal)[1])
        for t in api:
            f=t['function']
            if f['name'] in ('execute_grasp_attempt','execute_robot_action','place_on_support'):
                f['description']+=' 执行期间仿真时钟推进，响应返回时本次动作区间已过去。未记录的运动画面无法事后回看。'
        return cfg,api,goal,budget

    def call(self,s,n,a,ev):
        start=float(s.d.time)
        out=super().call(s,n,a,ev)
        end=float(s.d.time)
        if end>start:
            stream=s.stream
            rows=[] if stream is None else [r for r in stream.log if start<=r['time_s']<=end]
            out=dict(out,elapsed=dict(interval_sim_s=[start,end],
                      active_reference=None if stream is None else stream.reference,
                      recorded_in_active_stream=len(rows),
                      bounds=None if not rows else [[r['revision'],r['time_s']] for r in (rows[0],rows[-1])]))
        return out

if __name__=='__main__':
    tag,mode,gpu=sys.argv[1:]
    p=Interval(mode)
    if tag=='check':
        from types import SimpleNamespace
        import json
        samples=[]
        for case in ('change','constant','other'):
            x=Interval(case)
            cfg,tools,goal,limit=x.setup()
            assert limit is None and x.sim_class is Policy.sim_class
            for count in (0,1):
                exposed=x.tools_for(SimpleNamespace(ops=[None]*count),tools)
                assert {f['function']['name'] for f in exposed}=={f['function']['name'] for f in tools}
            samples.append(json.dumps([cfg,tools,goal,x.system],sort_keys=True))
        assert len(set(samples))==1
        print('same initial conditions and interface',len(tools),goal)
    else:
        print(run(tag,model=Service(262144,port=18740+int(gpu),thinking=False,timeout=None),
                  experiment=p,effort='low',limit=None))
