"""Post hoc only: pair attempted relative motions by actual operation, never by task order."""
from pathlib import Path
import sys,json
import numpy as np

def check(root):
    ops=json.loads((root/'operations.json').read_text())
    events=json.loads((root/'events.json').read_text())
    rows=[]
    for op in ops:
        if op['intent'].get('action')!='move_relative':continue
        a=op['intent']
        call,=[c for c in events['calls'] if c['result'].get('attempt_id')==op['attempt_id']]
        def raw(i):
            return json.loads((root/f'{i}.response.json').read_text())['raw'].split('<tool_call>')[0]
        start=np.array(op['actual_before']['tcp_pose']['T_base_tcp'])
        end=np.array(op['actual_after']['tcp_pose']['T_base_tcp'])
        u=np.array(a['translation_m'])
        nominal=start[:3,:3]@u if a['frame']=='tcp' else u
        actual=end[:3,3]-start[:3,3]
        np.testing.assert_allclose(actual,op['actual_base']['translation_m'],rtol=0,atol=1e-10)
        if 'goal_tcp' in op:
            np.testing.assert_allclose(nominal,np.array(op['goal_tcp'])[:3,3]-start[:3,3],atol=1e-10)
        i=call['i']
        rows.append(dict(episode=root.name,operation=op['operation_number'],attempt=op['attempt_id'],
                         frame=a['frame'],command=u.tolist(),nominal_base_m=nominal.tolist(),
                         measured_base_m=actual.tolist(),status=op['status'],reason=op.get('reason'),
                         elapsed=op['actual_after']['sim_time']-op['actual_before']['sim_time'],
                         preceding_text=[raw(j)[:180] for j in range(max(0,i-2),i+1)],
                         following=raw(i+1)[:180] if (root/f'{i+1}.response.json').exists() else None))
    return rows

if __name__=='__main__':
    print(json.dumps([row for arg in sys.argv[1:] for row in check(Path(arg))],ensure_ascii=False,indent=1))
