"""R04F, post-run. No hidden object data in the depth predictor or agent."""
import json,sys
from pathlib import Path
from hashlib import sha256
import numpy as np
import mujoco
from rua_r05.signal_history import one,check
from rua_r05.sheet_delivery import capture_images
from r03_plan import predict
from rua_r05.completed_run import collect

def offline(root):
    p=Path(root)
    ledger=one(p.glob('?'*32+'.jsonl'))
    es=list(map(json.loads,ledger.open()))
    controls=list(map(json.loads,(p/'control/audit.jsonl').open()))
    rows=list(map(json.loads,(p/'evaluation/a11.jsonl').open()))
    def event(kind):return one(e for e in es if e['kind']==kind and e.get('execution','').endswith('/1302'))
    control=controls[-1]
    dispatch=event('dispatch')
    cmd=dispatch['cmd']
    check(cmd==control['cmd'] and control['start']==195 and control['end']==198,'command')
    snap=one(e for e in es if e['kind']=='sample' and e['state']['steps']==195)
    question=json.load((p/'67.wire').open())
    capture=capture_images(p,snap,question)
    check(capture['verified'],'pre-dispatch visibility')
    response=one(one(json.load((p/'67.response').open())['choices'])['message']['tool_calls'])
    args=json.loads(response['function']['arguments'])
    check(response['function']['name']=='move' and args['frame']=='world_delta','decision')
    check(np.array_equal(np.array(snap['state']['eef'])+args['xyz_m'],cmd['xyz']),'reference')
    feedback=one(m for m in json.load((p/'68.wire').open())['messages'] if m.get('tool_call_id')==response['id'])
    receipt=json.loads(feedback['content'])['receipt']
    check(receipt['execution']==dispatch['execution'] and receipt['status']=='interrupted','ack')
    first=control['receipt']['first']
    relevant=[r for r in rows if r['key'][0]==dispatch['execution']]
    palm=next(r for r in relevant if any(12 in c[2:4] for c in r['pairs']))
    check(palm['index']==first['sample'] and first['part']=='palm','contact')
    m=mujoco.MjModel.from_xml_path(str(p/'actual.xml'))
    pairs=[]
    for a,b,u,v,gap,pos,*_ in palm['pairs']:
        if 12 not in (u,v):continue
        check([int(m.geom_bodyid[k]) for k in (a,b)]==[u,v],'body identity')
        pairs.append(dict(bodies=[u,v],geoms=[m.geom(k).name for k in (a,b)],gap=gap,point=pos))
    shadows=[]
    for j in (10,11,12,13):
        r=controls[j]
        s=next(e for e in reversed(es) if e['kind']=='sample' and e['state']['steps']==r['start'])
        path=p/f"{s['source_index']}.npz"
        with np.load(path,allow_pickle=False) as z:
            for k,h in s['hashes'].items():check(sha256(z[k].tobytes()).hexdigest()==h,'depth')
            pred=predict(p/'actual.xml',z,z['arm_q'],r['cmd'],locate=True,inspect_gap=True)
        for key in ['joints','seconds']:pred.pop(key)
        if j!=13:
            saved=one(t['record'] for t in es if t['kind']=='workspace_plan' and t['record']['ref']=={10:'p17',11:'p18',12:'p22'}[j])
            check(saved['snapshot']==s['snapshot_id'] and saved['prediction']['peak']==pred['peak'],'preview')
        shadows.append(dict(operation=j,capture=path.name,actual=r['receipt']['status'],
                            predicted_online=j!=13,prediction=pred))
    session=collect(p)
    return dict(first_palm_pairs=pairs,physical_time=palm['time'],first=first,call=response,
        ack={k:receipt.get(k) for k in ['status','reason','execution','steps','stage']},
        capture=capture,terminal=es[-1],closure=session['closure'],usage=session['root_usage'],
        answer=session['terminal_model_messages'][-1],delegated=session['delegated_responses'],
        checks={k:v['status'] for k,v in session['checks'].items()},comparisons=shadows)
if __name__=='__main__':
    print(json.dumps(offline(sys.argv[1]),indent=2,allow_nan=False))
