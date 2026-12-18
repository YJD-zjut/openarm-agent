"""Same noncontact task. Compact default telemetry, full measurements remain queryable."""
from copy import deepcopy
from agent import spec
from rua_perception.active_view import ViewTask, run, infer, put


def compact(x):
    if isinstance(x,dict):
        return {k:compact(v) for k,v in x.items()}
    if isinstance(x,list):
        return [compact(v) for v in x]
    return round(x,6) if isinstance(x,float) else x


class ViewFeedback(ViewTask):
    def setup(self):
        self.full={}
        cfg,api,task,budget=super().setup()
        cfg['condition']='wrist-projection-and-compact-v1'
        api.extend([
            spec('project_points','按快照相机几何投影自己选择的Base三维点。像素从左上向右下，画内不保证可见，不规划动作。',
                 dict(snapshot_id=dict(type='string'),camera=dict(type='string',enum=['d415','d435']),
                      points_m=dict(type='array',minItems=1,items=dict(type='array',minItems=3,maxItems=3,items=dict(type='number')))),
                 ['snapshot_id','camera','points_m']),
            spec('read_exact','按返回的record读取历史完整数字回执。默认遥测保留6位小数，完整记录不改变当前状态。',
                 dict(record=dict(type='integer')),['record'])])
        return cfg,api,task,budget

    def call(self,sim,n,a,ev):
        if n=='read_exact':
            return dict(historical_record=a['record'],result=deepcopy(self.full[a['record']]))
        if n=='project_points':
            sid=a['snapshot_id']
            destination=sim.cameras_by_id[sid,a['camera']]
            # Caller supplies coordinates. No claim of a measured source pixel.
            result=destination.project_evidence(destination,a['points_m'])
            result.pop('source')
            result.update(point_source='caller supplied',historical=sid!=sim.snap)
        else:
            result=super().call(sim,n,a,ev)
        key=len(ev['calls'])
        self.full[key]=deepcopy(result)
        put(sim.run/f'exact-{key}.json',result)
        return dict(**compact(result),record=key)


if __name__=='__main__':
    print(run('DM-view-feedback',model=infer,experiment=ViewFeedback('S04'),limit=512))
