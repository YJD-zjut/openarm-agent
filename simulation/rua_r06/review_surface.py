"""Independent recomputation, conditional on supplied surface medians and layout."""
from hashlib import sha256
import io,json,subprocess,sys
import numpy as np
from scipy.spatial.transform import Rotation
from rua_r06.reconcile import check


def review(repo):
    def read(key):
        return subprocess.check_output(['git','-C',repo,'show',
            '734bdc0:research/r06_monitor/M07-SURFACE/'+key])
    files={}
    for line in read('SHA256SUMS').decode().splitlines():
        digest,key=line.split()
        raw=read(key)
        check(sha256(raw).hexdigest()==digest,'manifest')
        files[key]=raw
    k=json.loads(files['layout.json'])['block0']
    with np.load(io.BytesIO(files['physics.npz']),allow_pickle=False) as data:
        time=data['time']
        xyz=data['qpos'][:,k:k+3]
    check(np.all(np.diff(time)>0) and xyz.shape==(len(time),3),'physical samples')
    out=[]
    for row in json.loads(files['visible.json']):
        a,b=row['t']
        i,j=np.searchsorted(time,[a,b])
        check(time[i]==a and time[j]==b and j>i,'time')
        motion=1000*(xyz[j]-xyz[i])
        errors=[]
        for p in row['pairs']:
            x,y=p['first'],p['second']
            check(all(v['source']['camera']==row['camera'] and v['source']['time_s']==t
                      for v,t in ((x,a),(y,b))),'source')
            check(all(p[key] is None for key in ['same_object','load_transfer','dispatch_authorization']),'scope')
            u,v=np.array(x['base_m']),np.array(y['base_m'])
            pose=lambda z:Rotation.from_quat(z['quat_xyzw'])
            expected=pose(y).apply(pose(x).inv().apply(u-x['tcp_m']))+y['tcp_m']
            fixed=np.linalg.norm(v-u)
            hand=np.linalg.norm(v-expected)
            np.testing.assert_allclose([fixed,hand],[p['difference_from_static_prediction_m'],
                 p['difference_from_hand_prediction_m']],rtol=0,atol=1e-12)
            errors.append(dict(actual_error_mm=np.linalg.norm(1000*(v-u)-motion),
                               static_mm=1000*fixed,hand_mm=1000*hand))
        out.append(dict(camera=row['camera'],t=row['t'],actual_mm=motion.tolist(),
                        max_excursion_mm=1000*np.linalg.norm(xyz[i:j+1]-xyz[i],axis=1).max(),
                        comparisons=errors))
    ref=json.loads(files['audit.json'])
    check(len(ref)==len(out),'coverage')
    for r,d in zip(ref,out):
        check(r['camera']==d['camera'] and r['t']==d['t'],'identity')
        np.testing.assert_allclose(d['actual_mm'],r['actual_mm'],atol=1e-9,rtol=0)
        np.testing.assert_allclose([v['actual_error_mm'] for v in d['comparisons']],r['error_mm'],atol=1e-9,rtol=0)
    return out


if __name__=='__main__':
    print(json.dumps(review(sys.argv[1]),indent=2))
