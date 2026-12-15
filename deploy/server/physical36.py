import numpy as np,json,sys,os
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from collect18m import task,cases
from viewpoint10 import MetricView
from ledger36 import Episode
spec=json.loads(Path('job.json').read_text())
k=spec['key']
cases[k]=spec['num'],spec['task'],0
t=task('QA',k)
s=t.sim_class(t.setup()[0])
t.sim=s
t.slot.mkdir(exist_ok=True,parents=True)
(t.slot/'run.json').write_text(json.dumps(dict(run=s.run.name)))
ev=dict(requests=[],calls=[],termination='pending')
ledger=Episode(s.run,body='Panda',policy='fixed-first',capability='A34/'+spec['arm'])
def call(tool,**params):
    r=t.call(s,tool,params,ev)
    ev['calls'].append(dict(tool=tool,args=params,i=len(ev['calls']),result=r))
    ledger.emit('receipt',tool=tool,params=params,result=r)
    return r
try:
    call('get_robot_snapshot')
    ref=np.load(Path('runs/cross14')/str(spec['num'])/'agentview.npz')
    for key,dkey in [('rgb','agentview'),('z','agentview_z'),('K','agentview_K'),('T','agentview_T')]:
        assert np.array_equal(ref[key],s.data[dkey]),key
    ledger.observe(s.snap,['agentview'],int(s.data['steps']))
    masks=np.load(Path(os.environ['N36'])/'inputs'/f"m{spec['query_id']}.npz")[spec['arm']]
    ledger.emit('candidate',observation=s.snap,query=spec['target'],camera='agentview',source=spec['query_id'],count=len(masks),executable=False)
    if not len(masks):ev['termination']='no_candidate'
    else:
        def locate(v,q,rect,prediction=None):
            assert np.array_equal(v.image[:,:,::-1],ref['rgb'])
            return MetricView.original36(v,q,None,prediction=(masks[0].astype('float32'),dict(method=spec['arm'])))
        MetricView.original36=MetricView.locate
        MetricView.locate=locate
        r=call('locate_object',query=spec['target'].replace('_',' '),camera='agentview',snapshot_id=s.snap,box=[0,0,1000,1000])
        opts=r.get('preview',{}).get('options',[])
        if not opts:ev['termination']='no_preview'
        else:
            result=call('execute_grasp_attempt',preview_id=opts[0]['preview_id'],after_operation=0)
            ev['termination']=result.get('status','rejected')
finally:
    (s.run/'events.json').write_text(json.dumps(ev))
    s.close()
