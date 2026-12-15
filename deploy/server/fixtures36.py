from pathlib import Path
import numpy as np, torch, hashlib, sys, json, shutil, random
root=Path.cwd()
lib=next(Path('v10/benchmark/lib').glob('python*/site-packages/libero/libero'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
fixtures=root/'fixtures'
fixtures.mkdir(exist_ok=True)
tasks=[]
for line in Path(__file__).with_name('source36.sha256').read_text().splitlines():
    digest,name=line.split()
    src=lib/'init_files/libero_object'/name
    assert sha(src)==digest
    task=src.stem
    target=task.removeprefix('pick_up_the_').removesuffix('_and_place_it_in_the_basket')
    bddl=lib/'bddl_files/libero_object'/(task+'.bddl')
    assert '(In '+target+'_1 basket_1_contain_region)' in bddl.read_text()
    tasks.append((task,target,np.asarray(torch.load(src,weights_only=False)),bddl))
assert len(tasks)==10
rng=random.Random(3615)
ids=sorted(set(range(50))-{0,4,7,9,12,13,16,18,22,23,24,28,31,36,39,43,47,49})
rng.shuffle(ids)
def job(key,num,arm,target,task,index,**extra):
    return dict(key=key,num=num,arm=arm,target=target,task=task,index=index,training_allowed=False,**extra)
queue=[]
a34=root.parents[0]/'A34-JmQkCfnE/setup/a21/simulation/runs/cross14'
for i in range(8):
    src=a34/str(3400+i)
    f=fixtures/src.name
    f.mkdir(exist_ok=True)
    for fn in ['task.bddl','states.npy','cameras.json','source.json','agentview.npz']:
        shutil.copyfile(src/fn,f/fn)
    info=json.loads((f/'source.json').read_text())
    assert info['valid']
    for arm in 'ABC':
        queue.append(job('F'+str(i)+arm,3400+i,arm,info['names'][0][:-2],info['task'],info['index'],query_id=i*8+int(i>=4)))
cam=json.loads((fixtures/'3400/cameras.json').read_text())['far']
a=np.deg2rad(12);c,s=np.cos(a),np.sin(a);u,v=np.cos(a/2),np.sin(a/2)
w,x,y,z=cam["quat"]
angled=dict(pos=(np.array([[c,-s,0],[s,c,0],[0,0,1]])@cam["pos"]).tolist(),quat=[u*w-v*z,u*x-v*y,u*y+v*x,u*z+v*w],fovy=cam["fovy"])
for i in ids:
    for j in rng.sample(range(10),10):
        task,target,states,bddl=tasks[j]
        for arm in rng.sample(['base','local','angle'],3):
            num=4000+2*(i*10+j)+int(arm=='angle')
            f=fixtures/str(num)
            if not f.exists():
                f.mkdir()
                np.save(f/'states.npy',states[i:i+1])
                assert len(states[i:i+1])==1
                shutil.copyfile(bddl,f/'task.bddl')
                (f/'cameras.json').write_text(json.dumps(dict(far=angled if arm=='angle' else cam)))
            queue.append(job(f'N{i:02d}{j}{arm}',num,arm,target,'libero_object/'+task,i,state_sha=sha(f/'states.npy')))
assert len(queue)==984
Path('queue.json').write_text(json.dumps(queue,indent=1))
