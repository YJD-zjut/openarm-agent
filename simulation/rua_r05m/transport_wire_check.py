"""Test candidate feedback at the full serial boundary, never move a body."""
from pathlib import Path
from unittest.mock import patch
import json
import os
from backend import TransportSearchFailure
from rua_r05m.simple_framework import SimpleRelocate


def main():
    policy=SimpleRelocate(semantic_port=19150)
    cfg,api,_,_=policy.setup()
    s=policy.sim_class(cfg)
    policy.started(s)
    try:
        ev={'observations':[],'calls':[]}
        rows=[]
        before=(s.d.time,s.d.qpos.tobytes(),s.d.qvel.tobytes(),s.d.ctrl.tobytes())
        with patch.object(s,'move',side_effect=AssertionError('unexpected motion')),\
             patch.object(s,'_integrate',side_effect=AssertionError('unexpected integration')):
            for i in range(3):
                sid=policy.call(s,'get_robot_snapshot',{},ev)['snapshot_id']
                args=dict(snapshot_id=sid,after_operation=i,x_m=.50,y_m=.20)
                if i==1:
                    error=TransportSearchFailure([{'result':'transport_ik'}]*9)
                    with patch.object(s,'place',side_effect=error):
                        r=policy.call(s,'place_on_support',args,ev)
                    assert r['transport_search']==error.summary
                else:
                    r=policy.call(s,'place_on_support',args,ev)
                    assert r['reason']=='placement_precondition' and 'transport_search' not in r
                assert r['operation_number']==i+1 and r['attempt_id']==s.ops[i]['attempt_id']
                assert r['status']=='stopped' and not r['partial'] and r['refresh_required']
                assert not s.locked and not r['halted'] and not s.snap and not s.planner.payload
                assert before==(s.d.time,s.d.qpos.tobytes(),s.d.qvel.tobytes(),s.d.ctrl.tobytes())
                rows.append({k:r[k] for k in ('attempt_id','operation_number','reason','transport_search') if k in r})
        assert len({r['attempt_id'] for r in rows})==3
        out=dict(run=s.run.name,rows=rows,scope='Middle exception synthetic. No model, load or motion. Independent negative controls before and after.')
        Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2))
        print(rows)
    finally:
        s.close()


if __name__=='__main__':
    main()
