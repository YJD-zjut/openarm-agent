"""Independent signed cylinder/plane gap and actual support loads, not a release gate."""
from pathlib import Path
import sys,os,json,gzip
import numpy as np
from scipy.spatial.transform import Rotation
from model import make,axes,table,half
out=Path(os.environ['R04_OUTPUT'])
for trial in sys.argv[1:]:
    p=Path('runs')/(out.parent/f'R04M-{trial}/log').read_text().split()[1]
    load=lambda n:json.loads((p/(n+'.json')).read_bytes())
    m=make(load('config'))
    i=load('layout')['block0']
    r,h=m.geom('block0').size[:2]
    a=np.load(p/'physics.npz')
    normal=axes[:,2]
    pos=a['qpos'][:,i:i+3]
    up=Rotation.from_quat(np.roll(a['qpos'][:,i+3:i+7],-1,axis=1)).as_matrix()[:,:,2]
    cos=np.clip(np.abs(up@normal),0,1)
    gap=((pos-table)@normal-half[2]-h*cos-r*np.sqrt(1-cos**2))*1e3
    vals=[]
    for x in map(json.loads,gzip.open(p/'solve.jsonl.gz')):
        if x['target']!='block0':continue
        c=[i for i in x['contacts'] if i['role']=='table']
        vals.append([x['solve_s'],min((i['gap_m']*1e3 for i in c),default=np.nan),sum(np.dot(normal,i['force_N']) for i in c)])
    v=np.array(vals)
    for s in load('stages'):
        mask=(v[:,0]>=s['initial_time'])&(v[:,0]<s.get('finished_time',np.inf))
        if not mask.any():continue
        sub=v[mask]
        print(trial,s['label'],len(sub),'min_gap_mm',round(np.min(sub[:,1],initial=0,where=np.isfinite(sub[:,1])),4),
              'deeper_than_1.5mm_samples',int((sub[:,1]<-1.5).sum()),'peak_table_N',round(sub[:,2].max(),4))
    print('last geometry sample',a['time'][-1],gap[-1],'solve',v[-1].tolist())
    np.savetxt(out/(trial+'-gap.tsv'),np.column_stack((a['time'],gap,np.degrees(np.arccos(cos)))),header='s analytic_mm tilt_deg')
    np.savetxt(out/(trial+'-load.tsv'),v,header='solve_s table_min_gap_mm normal_N')
