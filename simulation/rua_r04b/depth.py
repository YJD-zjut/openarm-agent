import hashlib,json,sys,os
import numpy as np
from pathlib import Path
from rua_r04a.panda_files import archive
base,peer=map(Path,sys.argv[1:])
out=Path(os.environ['R04_OUTPUT'])
sha=lambda b:hashlib.sha256(b).hexdigest()
for tag in ('R04S151','R04S152'):
    p=base/'r03c_data'/tag
    events=list(map(json.loads,next(p.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    fs=json.loads((p/'files.json').read_bytes())
    d=peer/'r04b_checks'/tag
    idx={x['snapshot']:x for x in json.loads((d/'index.json').read_bytes())}
    count=0;points=[]
    for e in events:
        if e['kind']!='sample':continue
        sid=e['snapshot_id'];x=idx.pop(sid)
        f=d/x['source']
        assert f.name==str(e['source_index'])+'.npz' and x['source_sha256']==fs[f.name] and sha(f.read_bytes())==x['extracted_sha256']
        with np.load(f) as data:
            for cam in ('agentview','robot0_eye_in_hand'):
                K,T,z=[data[cam+k] for k in ('_K','_T','_z')]
                for k in ('_K','_T','_z'):
                    assert sha(data[cam+k].tobytes())==e['hashes'][cam+k]
                    count+=1
                assert np.allclose(T[:3,:3].T@T[:3,:3],np.eye(3)) and np.linalg.det(T[:3,:3])>0
                for a in events:
                    if a['kind']!='metric':continue
                    r=a['result'];q=r['query']
                    if q['snapshot_id']!=sid or q['camera']!=cam:continue
                    u,v=q['x'],q['y']
                    gap=float(np.ptp(z[v-1:v+2,u-1:u+2]))
                    point=T[:3,:3]@np.linalg.solve(K,[u,v,1])*z[v,u]+T[:3,3]
                    assert z[v,u]==r['axial_m'] and gap==r['depth_span_m']
                    points.append(dict(query=q,err=float(np.linalg.norm(point-r['world_m'])),span=gap))
    assert not idx and max(x['err'] for x in points)<1e-6
    print(tag,count,len(points),max(x['err'] for x in points))
    (out/(tag+'.json')).write_text(json.dumps(points))
for tag in ('R04S201','R04S202','R04S203','R04S204'):
    p=peer/'r03c_data'/tag
    files,n,wire,data=archive(p)
    f=next(p.glob('?'*32+'.jsonl'))
    assert sha(f.read_bytes())==files[f.name]
    e=list(map(json.loads,f.read_bytes().splitlines()))
    turns=[]
    for i in range(1,n+1):
        w=wire(i)
        offered=[t['function']['name'] for t in w.get('tools',[])]
        if 'maintain_pose' not in offered: print(tag,i,'restricted',offered)
        reply=json.loads((p/f'{i}.response').read_bytes())
        turns.append([i,reply['usage']['total_tokens'],[c['function']['name'] for c in reply['choices'][0]['message'].get('tool_calls',[])]])
    a=data('a11.jsonl')
    rows=[r for r in a if r['terminal']]
    def pos(r):return np.array(r['objects']['19']['xyz'])
    def both(r):return {0 if g in (14,15) else 1 for g,b,ok in r['fingers'] if b==19 and ok and g in (14,15,16,17)}=={0,1}
    high=next((r for r in rows if both(r) and not r['objects']['19']['links'] and pos(r)[2]-pos(rows[0])[2]>.03),None)
    disp=[r for r in e if r['kind']=='dispatch']
    errors=[r['time'] for r in a if r['error']]
    effects=[(round(r['time']*20),r['action'],both(r),round(float(pos(r)[2]-pos(rows[0])[2])*1000,2))for r in rows]
    dx=None if high is None else float((pos(rows[-1])-pos(high))[0]*1000)
    print(tag,n,sum(t[1] for t in turns),e[-1]['locked'],e[-1]['unknown'],dx,errors[:1],effects[-2:])
    (out/(tag+'.json')).write_text(json.dumps(dict(turns=turns,answer=reply['choices'][0]['message']['content'],end=e[-1],dx=dx,effects=effects,errors=errors,dispatch_count=len(disp))))
