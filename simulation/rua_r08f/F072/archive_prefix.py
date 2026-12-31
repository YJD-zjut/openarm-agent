from rua_r08f.interrupted import *
from rua_r05.placement_windows import partition
from rua_r06.release_withdrawal import measure
from math import dist
from rua_r08f.episode_check import run_dir
root=run_dir('SF072')
job=Path('runs/r08-jobs/R08SF072')
ev=lines(next(root.glob('?'*32+'.jsonl')))
pending=tail(root,ev)
charged=ev[:-2]
cost=received(root,charged)
check(pending['charge_before']==cost['main']['total'],'cost')
owned=owners(charged,root.name,root)
streams=completed_streams(root,charged)
ops=lines(root/'control/audit.jsonl')
linked=panda_links(charged,ops)
verify_boxes(root/'actual.xml','R08Z')
phys=lines(root/'evaluation/a11.jsonl')
frames=lines(root/'evaluation/trace.jsonl')
n=ops[-1]['end']
check(n==len(frames) and len(phys)==25*n+len(ops) and [round(x['time']*20) for x in phys if x['terminal']]==[x['end'] for x in ops],'sample coverage')
k=next(i for i,e in enumerate(ev) if e['kind']=='research_followup')
a,b=partition(phys,ev[:k],ev[k:])
check(len(b)==1 and len(linked)==len(ops)-1==9,'no subsequent commands')
p=placement(a,19)
q=measure(ev[:k],a)['releases']
def pos(x,key='19'):return x['objects'][key]['xyz']
diag=dict(start=pos(a[0]),end=pos(a[-1]),peak_dz_m=max(pos(x)[2]-pos(a[0])[2] for x in a),
           xy_m=dist(pos(a[0])[:2],pos(a[-1])[:2]),blue_peak_displacement_m=max(dist(pos(a[0],'21'),pos(x,'21')) for x in a))
print(cost['main'],diag,q,flush=True)
trace=dict(run=root.name,version='c0604653',terminal_event=False,reason='2027-01-01 00:56:55 CST Owner pause during model generation. No outstanding dispatch, no resubmission.',pending=pending,charged=cost,owner=owned,steps_including_reset=n,linked=len(linked),goal1=p,release=q,measured=diag,goal2='No actuation before requested pause. Unscored.',preview=[dict(ref=e['ref'],seconds=e['seconds'],scratch=e['scratch_integrations'],public=e['public']) for e in ev if e['kind']=='osc_estimate'],loads={str(slot):loads(root/f'evaluation/loads{extra}.jsonl.gz',n,slot) for slot,extra in [(19,''),(21,'-21')]})
print(trace['loads'],pending,flush=True)
dest=Path('rua_r08f/F072')
files=[Path('runs/g-attempt-R08SF072'),job/'log',job/'gpu.csv',job/'unit.txt',Path('runs/r08-memory/SF072.jsonl'),Path('runs/R08SF072-launch.log')]
dest.mkdir()
trace['archive']=export(root,files,dest,{root/f'{i}.wire' for i in (1,18,19,20)})
for name,data in [('partial',trace),('streams',streams)]:
 with (dest/(name+'.json')).open('x') as f:json.dump(data,f,indent=1,allow_nan=False)
