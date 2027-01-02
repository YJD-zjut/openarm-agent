"""Replay only sensor transforms and check delivery, before any effects audit."""
import json
from rua_r08m.effects import read
from rua_r08m.foundation.balance import one
from rua_r08m.foundation.controls import check_sensor
from .cell_view import exact
from .height_study import camera
from .carried_height import readback,present
from .landing_depth import prior,read_anchor


def verify(path,job,trace):
    ops=read(path/'operations.json')
    stages=read(path/'stages.json')
    logs={e['cid']:e for e in trace if e['event']=='height_read'}
    assert len(logs)==sum(e['event']=='height_read' for e in trace)
    def get(name):return (path/name).read_bytes()
    rows=[]
    for call in read(path/'events.json')['calls']:
        for item in call['result'].get('components',[]):
            key=item['id']
            r=item['result']
            if item['tool']!='get_robot_snapshot' or not r.get('snapshot_id'):continue
            log=logs.pop(key)
            cmd=one([e for e in trace if e['event']=='program_component' and e['cid']==key])
            assert call['i']==cmd['turn'] and call['id']==cmd['parent']
            assert log['snapshot']==r['snapshot_id'] and cmd['host_ns']<=log['started_ns']
            src=prior(ops[:r['operation_number']],stages,r['clock']['sample_s'])
            view=r.get('height_readback')
            assert log['attached']==(view is not None)
            delivered=[]
            if log['error'] or src is None:
                assert view is None
            else:
                region=read_anchor(get,path.name,*src)
                f=camera(get,path.name,r)
                assert exact(present(readback(r,f,src,region)),view)
            following=[e['turn'] for e in trace if e['event']=='stream_send' and e['turn']>cmd['turn']]
            if view is not None:
                check_sensor(view)
                for t in following:
                    msgs=read(job/'requests'/f'{t}.wire')['messages']
                    hist=one([json.loads(m['content']) for m in msgs if m.get('tool_call_id')==call['id']])
                    seen=([c['result'] for c in hist['components'] if c['id']==key]
                          if 'components' in hist else hist['calls'])
                    for x in seen:
                        if x.get('snapshot_id')==r['snapshot_id'] and 'height_readback' in x:
                            assert exact(view,x['height_readback'])
                            delivered.append(t)
            rows.append(dict(turn=call['i'],cid=key,snapshot=log['snapshot'],ms=log['elapsed_ns']/1.e6,
                             error=log['error'],readback=view,shown_on=delivered,next_request=following[:1]))
    assert not logs
    return rows
