"""Post hoc Panda pad/fixture comparison. Never imported by the runtime."""
import json,sys
from pathlib import Path
import numpy as np
import mujoco as mj
from hashlib import sha256
from r01_a11_guard import PAD
from rua_r05.signal_history import check,one
from rua_r05.placement_windows import verify_boxes

def project(r,half,body):
    obj=r['objects'][str(body)]
    R=np.empty(9)
    mj.mju_quat2Mat(R,np.array(obj['quat']))
    return obj['xyz'][2]+abs(R.reshape(3,3)[2]) @ half

def audit(root,through):
    xml=root/'actual.xml'
    verify_boxes(xml,'R04G')
    model=mj.MjModel.from_xml_path(str(xml))
    pads=[float(np.linalg.norm(model.geom_size[g])) for g in PAD]
    check(all(model.geom_type[g]==mj.mjtGeom.mjGEOM_BOX for g in PAD),'pad geometry')
    def read(path):
        data=path.read_bytes()
        return [json.loads(line) for line in data[:data.rfind(b'\n')+1].splitlines()]
    ledger=read(one(root.glob('?'*32+'.jsonl')))
    physical=read(root/'evaluation/a11.jsonl')
    controls=read(root/'control/audit.jsonl')
    task=one(e for e in ledger if e['kind']=='current_user_task')
    second=[e for e in ledger if e['kind']=='research_followup']
    out=[]
    for n in range(1,through+1):
        msg=json.loads((root/f'{n}.response').read_bytes())['choices'][0]['message']
        for call in msg.get('tool_calls') or []:
            f=call['function']
            if f['name']!='gripper' or json.loads(f['arguments'])['command']!='close':continue
            body=21 if second and n>second[0]['after_turn'] else 19
            g=one(i for i in np.flatnonzero(model.geom_bodyid==body) if model.geom_rgba[i,3]>0)
            check(not model.geom_pos[g].any() and np.allclose(model.geom_quat[g],[1,0,0,0]),'box origin')
            raw=(root/f'{n+1}.wire').read_bytes()
            check(one(e for e in ledger if e['kind']=='preflight' and e['turn']==n+1)['wire']==sha256(raw).hexdigest(),'next input')
            receipt=one(e['result'] for e in ledger if e['kind']=='receipt' and e['call_id']==call['id'])
            w=json.loads(raw)
            replies=[json.loads(m['content']) for m in w['messages'] if m['role']=='tool' and m['tool_call_id']==call['id']]
            record=dict(turn=n,body=body,call=call['id'],status=receipt['status'],
                        delivered_exactly=replies==[receipt],wire=sha256(raw).hexdigest())
            out.append(record)
            if not receipt.get('execution'):continue
            eid=receipt['execution']
            ctrl=one(c for c in controls if c['receipt']['execution']==eid)
            check(ctrl['cmd']['grip']==1,'close command')
            seq=[r for r in physical if r['key'][0]==eid]
            check(seq and seq[-1]['terminal'] and seq[-1]['time']==receipt['body']['time'],'physical end')
            clearance=min(z-radius-project(r,model.geom_size[g],body)
                for r in seq for (_,_,z),radius in zip(r['pads'],pads,strict=True))
            record.update(execution=eid,start=ctrl['start'],end=ctrl['end'],samples=len(seq),
                min_pad_bottom_minus_target_top_lower_bound_m=float(clearance),
                target_finger_samples=sum(any(b==body for a,b,ok in r['fingers']) for r in seq),
                end_tcp=seq[-1]['tcp'],end_target=seq[-1]['objects'][str(body)]['xyz'],
                end_gap_m=receipt['body']['gap_m'],reported=receipt['body']['contact_checks'])
    return dict(run=root.name,first_task=task['task'],through=through,closures=out,
        scope='Positive bound excludes pad overlap at logged samples. Nonpositive does not imply contact. No body or policy intervention.')
if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1]),int(sys.argv[2])),indent=2))
