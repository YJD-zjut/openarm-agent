"""Read-only exercise of three evidence providers using a real unmarked sensor frame."""
from liveha import task
from harness01.perception import query,digest
from harness01.readers import Reader
from viewpoint10 import MetricView
from pathlib import Path
from PIL import Image
import json,sys,numpy as np,subprocess,os,cv2,time
def read(p):return json.loads(p.read_text())
def inspect(k,worker):
    r=Path('runs')
    p=r/read(r/'H018f'/k/'run.json')['run']
    events=read(p/'events.json')
    c=next(c for c in events['calls'] if c['tool']=='locate_object')
    msg=read(p/f"{c['i']}.response.json")['choices'][0]['message']
    a=json.loads(next(t['function']['arguments'] for t in msg['tool_calls'] if t['id']==c['id']))
    cam=a['camera']
    original=np.array(Image.open(p/(a['snapshot_id']+cam+'.png')))
    def aligned():
        for f in sorted(p.glob('*.npz'),key=lambda x:int(x.stem)):
            with np.load(f) as s:
                if cam in s and np.array_equal(s[cam][25:,32:],original[25:,32:]):
                    return dict(s)
        raise ValueError('frame')
    d=aligned()
    K=d[cam+'_K']
    v=MetricView(d[cam],d[cam+'_z'],d[cam+'_T'],
                 dict(fx=K[0,0],fy=K[1,1],ppx=K[0,2]+.5,ppy=K[1,2]+.5),
                 a['snapshot_id'],cam,'libero','world')
    path=r/'reads'/k
    path.mkdir(parents=True)
    img=path/'raw.png'
    def predict(rgb,text):
        assert np.array_equal(rgb,d[cam])
        Image.fromarray(rgb).save(img)
        dest=path/'response.npy'
        print(json.dumps([str(img),text,str(dest)]),file=worker.stdin,flush=True)
        assert worker.stdout.readline().strip()=='done'
        return np.load(dest),dict(version='999e0328',input_rgb=digest(rgb))
    lane=Reader()
    lane.update(task=k,frame=digest(d[cam]))
    try:
        for name,opt in [('box',dict(box=a['box'])),('depth',dict(box=a['box'],depth_floor=float(d['surface']))),('clip',dict(predict=predict))]:
            t=time.monotonic()
            job=lane.submit(('task','frame'),query,v,a['query'],**opt)
            lane.update(unrelated=name)
            status,z=lane.receive(job,90)
            assert status=='proposal',status
            meta,parts=z
            records=[]
            for i,(mask,feat) in enumerate(parts):
                np.save(path/f'{name}{i}.npy',mask)
                records.append(dict(features=feat,digest=digest(mask)))
            print(json.dumps(dict(k=k,source=p.name,request=a,step=int(d['steps']),backend=name,
                                  elapsed=time.monotonic()-t,meta=meta,regions=records)),flush=True)
    finally:lane.close()
if __name__=='__main__':
    with subprocess.Popen(['../../v10/cpu/bin/python','clipha.py','../../v10/clip'],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,
                          env=dict(os.environ,PYTHONPATH='../../v10/torchlib')) as w:
        for k in sys.argv[1:]:inspect(k,w)
