"""Offline RB61/68/74 independent pose and contact check. No replay or force inference."""
from r04b_cross import runs
import numpy as np
from scipy.spatial.transform import Rotation
import json,sys,io
from pathlib import Path

def audit(path):
    print('management', (path/'ref').read_text().strip())
    table=json.loads(Path('../config/scene/measured_20261130.json').read_text())['protected']['front_table']['value']
    normal=Rotation.from_quat(list(table['pose']['orientation'].values())).as_matrix()[:,2]
    top=np.dot(list(table['pose']['position'].values()),normal)+table['primitives'][0]['dimensions'][2]/2
    conditions={}
    for group in ['RB61','RB68','RB74']:
        for k,x in runs(path/group).items():
            engine=x.get('engine.json')
            cfg=x['config.json']
            case=cfg['case']
            if engine:
                assert not engine['agent'] and engine['case']==case.split('-')[0]
                assert engine['enable']=={'native':0,'multi':16}[engine['mode']]
                assert engine['bit']==16 and engine['dt']==.001 and engine['disable']==0 and engine['version']=='3.6.0'
            assert conditions.setdefault(case,cfg)==cfg
            goal=1 if group=='RB74' else 0
            target='block'+str(goal)
            a=np.load(io.BytesIO(x['physics.npz']),allow_pickle=False)
            q=a['qpos']
            assert len(q)==len(x['contacts.json']) and np.allclose(np.diff(a['time']),.01)
            metrics=[]
            for i,(shape,dims) in enumerate(cfg['shapes09']):
                j=x['layout.json']['block'+str(i)]
                xyz=q[:,j:j+3]
                ref=x['evaluation.json']['objects'][i]
                net=xyz[-1,2]-xyz[40,2]
                peak=np.max(np.linalg.norm(xyz-xyz[40],axis=1))
                assert abs(net-ref['lift_m'])<1e-12 and abs(peak-ref['excursion_m'])<1e-12
                metrics.append([round(1000*net,4),round(1000*peak,4)])
                if shape=='cylinder':
                    up=Rotation.from_quat(np.roll(q[:,j+3:j+7],-1,axis=1)).as_matrix()[:,:,2]
                    rad,h=np.array(dims)/2
                    extent=h*np.abs(up@normal)+rad*np.linalg.norm(np.cross(up,normal),axis=1)
                    gap=(xyz@normal-top-extent)*1000
            contacts=[{b if a==target else a for a,b in pairs if target in (a,b)} for pairs in x['contacts.json'][-10:]]
            pads={'openarm_right_'+s+'_finger_collision' for s in ('left','right')}
            print(k,case,engine and engine['mode'],dict(target=target,net_peak_mm=metrics,
                last10_air_opposed=sum(pads<=c and 'front_table' not in c for c in contacts),
                last10_table=sum('front_table' in c for c in contacts),
                min_cylinder_plane_gap_mm=round(float(gap.min()),4),
                status=x['operations.json'][-1]['status'],reason=x['operations.json'][-1].get('reason')))

def excerpts(path):
    import ast,gzip
    folder=path/'RB79'
    print('extracts', (folder/'ref').read_text().strip())
    for line in (folder/'log').read_text().splitlines():
        tag,key,h,n,tail=line.split(' ',4)
        group={'RB59':'RB61','RB65':'RB68'}.get(tag,'RB74')
        assert any(row.split('\t')[0]==h and row.endswith('/'+key+'/solve.jsonl.gz')
                   for row in (path/group/'index.tsv').read_text().splitlines())
        extreme,lines=tail.split('original lines ')
        expected=ast.literal_eval(extreme.split(') ',1)[1])
        indices=ast.literal_eval(lines)
        data=list(map(json.loads,gzip.open(folder/(tag+'.jsonl.gz'))))
        assert len(data)==len(indices) and len(set(indices))==len(indices)
        assert np.allclose(np.diff([x['solve_s'] for x in data[-100:]]),.001)
        assert abs(data[-1]['solve_s']-(int(n)-1)*.001)<1e-8
        vals=[]
        for r in data:
            assert r['target']==('block1' if group=='RB74' else 'block0') and r['frame']=='world'
            hand=[c for c in r['contacts'] if c['role']=='hand']
            table=[c for c in r['contacts'] if c['role']=='table']
            vals.append([sum(np.dot(c['force_N'],c['on_target_normal']) for c in hand),
                         max([-c['gap_m'] for c in table]+[0]),
                         sum(c['force_N'][2] for c in hand),sum(c['force_N'][2] for c in table)])
        v=np.array(vals)
        for i,k in enumerate(['hand_normal_N','table_depth_m']):
            peak,number=expected[k]
            assert abs(peak-v[indices.index(number),i])<1e-8 and abs(peak-v[:,i].max())<1e-8
        print(tag,'extracted max hand normal N, table depth mm, last100 mean hand z N, last hand/table z N',
              np.round([v[:,0].max(),v[:,1].max()*1000,v[-100:,2].mean(),*v[-1,2:]],5).tolist())

if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    audit(Path(sys.argv[1]))
    excerpts(Path(sys.argv[1]))
