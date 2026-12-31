"""Read-only body tests at actual visible points, without evaluating task truth."""
import json
from pathlib import Path
import os,sys
import numpy as np
from scipy.spatial.transform import Rotation
from backend import Sim
from model import axes,pose
from plan import Planner
from .effects import read
from .support import ContactClock
from .free_sweep import default_body
from .chain_scope import at_pose,preview_scope,body_at


def study(run,n):
    m=default_body()
    assert ContactClock.prepare_grasp_preview is Sim.prepare_grasp_preview
    inset=getattr(ContactClock,'insertion',.010)
    requests=read(run/(str(n)+'.request.json'))['messages']
    views={}
    record=[]
    for i,r in enumerate(requests):
        if r['role']!='tool':
            continue
        ans=json.loads(r['content'])
        if ans.get('surfaces') and ans.get('snapshot_id'):
            views[ans['snapshot_id']]=ans['surfaces']
        if requests[i-1]['role']!='assistant':
            continue
        calls=requests[i-1].get('tool_calls',[])
        if len(calls)!=1 or calls[0]['function']['name']!='prepare_grasp_preview':
            continue
        args=json.loads(calls[0]['function']['arguments'])
        sid,cam,idx=[args[k] for k in ('snapshot_id','view','index')]
        frame=read(run/(sid+'.json'))
        assert frame['run_id']==run.name and frame['snapshot_id']==sid
        item=views[sid][cam][idx]
        assert item==read(run/(sid+'.surfaces.json'))[cam][idx]
        q=frame['joint_state']['position']
        g,start=body_at(m,q)
        assert np.allclose(start,frame['tcp_pose']['T_base_tcp'],atol=1e-9,rtol=0)
        scope=preview_scope(g,item['top'],inset)
        # Validate the continuous bound by also sampling the exact nominal
        # orientation family. This is a geometry check, not a new action.
        for name,rise in [('contact',0.),('approach',.081)]:
            center=item['top']+axes[:,2]*(rise-inset)
            tested=[at_pose(g,pose(center,axes@Rotation.from_euler('ZX',[float(a),np.pi]).as_matrix()))['margin_mm']
                    for a in np.linspace(-np.pi,np.pi,361)]
            assert max(tested)<=scope[name]['margin_mm']+.0001
        record.append(dict(args=args,origin_sim_s=frame['sim_time'],tool_result=ans.get('error','options'),
                          top=item['top'],analytic=scope,shoulder=g['shoulder_axis_point'],
                          wrist=g['wrist_axis_point_in_tcp'],upper_m=g['shoulder_to_wrist_upper_bound']))
        if ans.get('options'):
            assert not any(scope[k]['outside_including_solver_tolerance'] for k in ('contact','approach'))
    assert record
    return dict(run=run.name,through=n,observed=record)


if __name__=='__main__':
    result=study(Path(sys.argv[1]),int(sys.argv[2]))
    Path(os.environ['R04_OUTPUT'],'families.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    for v in result['observed']:
        print(v['args']['index'],v['tool_result'],[v['analytic'][k]['margin_mm'] for k in ('contact','approach')])
