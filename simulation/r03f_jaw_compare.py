"""FS49/50. Reconcile input, control, mechanical and load clocks. No replay."""
from pathlib import Path
import gzip,hashlib,json,math,sys
import mujoco as mj
import numpy as np
from r03f_alignment import pair
from r03f_evidence import root,events
from rua_f.loads import channels

def records(tag,n):
    d=root/tag
    e=events(tag)
    assert not e[-1]['locked'] and not e[-1]['unknown']
    files=json.loads((d/'files.json').read_bytes())
    run=Path('runs')/json.loads(d.with_suffix('.json').read_bytes())['id']
    p=run/'actual.xml'
    xml=gzip.decompress((root/'FS49-50.xml.gz').read_bytes())
    assert hashlib.sha256(xml).hexdigest()==files['actual.xml']
    import xml.etree.ElementTree as ET
    for i in (1,2):
        finger=ET.fromstring(xml).find(f"./actuator/position[@joint='gripper0_finger_joint{i}']")
        assert finger.get('kp')=='1000' and finger.get('forcelimited')=='true'
        assert finger.get('forcerange')=='-20 20'
    if p.exists():
        assert p.read_bytes()==xml
        verify_compiled(p)
    return samples(d,n,files)

def verify_compiled(p):
    m=mj.MjModel.from_xml_path(str(p))
    assert list(m.actuator_trnid[-2:,0])==[7,8] and list(m.jnt_qposadr[7:9])==[7,8]
    assert np.all(m.actuator_forcelimited[-2:]) and np.all(m.actuator_forcerange[-2:]==[-20,20])
    assert np.all(m.actuator_gainprm[-2:,0]==1000) and np.all(m.actuator_biasprm[-2:,:3]==[0,-1000,0])
    assert np.all(m.actuator_gear[-2:,0]==1) and np.all(m.actuator_trntype[-2:]==0)
    assert np.all(m.actuator_gaintype[-2:]==0) and np.all(m.actuator_biastype[-2:]==1)
    assert np.all(m.actuator_dyntype[-2:]==0)

def finger_q(a):
    # Signed offsets in TCP frame, verified at every interior trace boundary.
    x=(np.asarray(a['pads'])-a['tcp'])@np.asarray(a['basis']).reshape(3,3)[:,0]
    return -x-np.array([.0035,-.0035])

def samples(d,n,files):
    path='evaluation/loads.jsonl.gz'
    assert hashlib.sha256((d/path).read_bytes()).hexdigest()==files[path]
    traces=(d/'evaluation/trace.jsonl').read_bytes().splitlines()
    ts=list(map(json.loads,traces))
    rows=[v for v in map(json.loads,gzip.open(d/'a11.jsonl.gz')) if not v['terminal']]
    loads=list(map(json.loads,gzip.open(d/path)))
    assert len(rows)==len(loads)==25*len(ts)
    for j in range(1,len(ts)):
        assert rows[j*25]['time']==ts[j-1]['state'][0]
        np.testing.assert_allclose(finger_q(rows[j*25]),ts[j-1]['state'][8:10],atol=1e-12,rtol=0)
    final=[]
    for i in range(n*25,n*25+50):
        a,b=rows[i],loads[i]
        pair(a,b)
        hand,table,_,compression=channels(b,[0,0,1]).tolist()
        final.append(dict(pads=a['pads'],tcp=a['tcp'],xyz=a['objects']['19']['xyz'],hand=hand,
                          table=table,compression=compression,
                          estimated_N=np.clip(1000*(a['ctrl'][-2:]-finger_q(a)),-20,20).tolist(),
                          ctrl=a['ctrl'][-2:]))
    f=[]
    for i in (0,1):
        a=rows[(n+i)*25]
        q=np.asarray(ts[n+i-1]['state'][8:10])
        assert ts[n+i-1]['state'][0]==a['time']
        f.append(np.clip(1000*(np.asarray(a['ctrl'][-2:])-q),-20,20).tolist())
    return traces[:n], [x['u'] for x in ts[n:n+2]],final,f

def compare(t):
    base={'FS49':'FS32','FS50':'FS37'}[t]
    cut,=[e for e in events(t) if e['kind']=='paired_boundary']
    assert cut['parent']==base
    n=cut['step']
    p,u,h,f=records(t,n)
    q,v,r,g=records(base,n)
    assert p==q and all(a[:6]==b[:6] and a[-1]==0 and b[-1]==-1 for a,b in zip(u,v,strict=True))
    assert all(a['ctrl']!=b['ctrl'] for a,b in zip(h,r))
    def first(k):return next((j for j in range(50) if h[j][k]!=r[j][k]),None)
    def unclipped(branch):
        return next((j for j,row in enumerate(branch) if min(map(abs,row['estimated_N']))<20),None)
    return dict(first_below_limit=dict(hold=unclipped(h),open=unclipped(r)),tag=t,base=base,steps=n,derived_joint_N=dict(hold=f,open=g),
        first_unequal_zero_based={k:first(k) for k in h[0]},
        peak_tcp_difference_mm=max(math.dist(a['tcp'],b['tcp'])*1000 for a,b in zip(h,r)),
        peak_object_difference_mm=max(math.dist(a['xyz'],b['xyz'])*1000 for a,b in zip(h,r)),
        last_hold=h[-1],last_open=r[-1])
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    for t in sys.argv[1:]:print(json.dumps(compare(t),allow_nan=False))
