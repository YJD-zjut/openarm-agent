"""Separate development pair. Add one optional, immutable first-lift opinion."""
import sys
from pathlib import Path
import json
from agent import spec
import fork19d

k=sys.argv[1]
class Request(fork19d.Higher):
    sealed=None
    def setup(self):
        cfg,api,t,b=super().setup()
        api.append(spec('read_first_lift_review',
                        '可选读取首次抬升时双相机的独立持物身份意见。可能错误，只适用于该次观测，重复读取没有新信息。'))
        return cfg,api,t,b
    def call(self,s,name,a,e):
        if name=='read_first_lift_review':
            if self.sealed is None:raise ValueError('no_lift_snapshot')
            return dict(**self.sealed,historical=s.ops!=self.sealed['operation_number'])
        z=super().call(s,name,a,e)
        if name=='execute_grasp_attempt' and 'fresh_snapshot' in z and self.sealed is None:
            def visual(view,noun):
                rows=map(json.loads,(fork19d.B/'views.jsonl').read_text().splitlines())
                r,=[v for v in rows if (v['k'],v['view'],v['noun'])==(k,view,noun)]
                return r['answer']
            g=visual('global','product')
            self.sealed=dict(snapshot_id=z['fresh_snapshot']['snapshot_id'],operation_number=s.ops,
                 source="fallible visual estimate, not ground truth",scope="first lift identity only",
                 global_product=g,wrist_object=visual('wrist','object'),
                 global_vs_request=('unknown' if g in ('other','insufficient visual evidence') else
                                    'match' if g=='chocolate pudding' else 'mismatch'))
        return z
fork19d.Higher=Request
fork19d.resume(k,'FQ',None)
