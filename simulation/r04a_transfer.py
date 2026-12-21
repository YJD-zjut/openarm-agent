"""Isolated developer intervention from S101 verified prefix. No policy or replay of unknown."""
import sys
import json
from pathlib import Path
from r03g_probe import control
from r04_workspace import Workspace
from r03f_evidence import events,root
from r03g_ledger import audit


def branch():
    tag='R04S101'
    audit(tag,False)
    log=events(tag)
    calls=[e['intent'] for e in log if e['kind']=='decision' and e['intent']['name'] in ('move','gripper')]
    receipts={e['call_id']:e['result'] for e in log if e['kind']=='receipt'}
    assert len(calls)==11 and receipts[calls[-1]['call_id']]['status']=='unknown'
    confirmed=calls[:8]
    assert all(receipts[c['call_id']]['status']=='motion_completed' for c in confirmed)
    assert receipts[confirmed[-1]['call_id']]['steps']==131
    query,=[e['result'] for e in log if e['kind']=='receipt' and e['result'].get('query')==
            dict(camera='agentview',snapshot_id='2163d9f57d4541878a1b3ab80ac7bcc5',x=170,y=210)]
    assert receipts[calls[8]['call_id']]['status']==receipts[calls[9]['call_id']]['status']=='motion_completed'
    return confirmed,calls[8]['args'],calls[9]['args'],query


def run(s,tag):
    if tag not in ('R04S121','R04S122'):raise ValueError(tag)
    prior,down,close,q=branch()
    s.source='replay'
    for j,c in enumerate(prior):
        r=s.actor('prior'+str(j),c['name'],c['args'])
        if r['status']!='motion_completed':return
    trace='evaluation/trace.jsonl'
    assert s.current()['steps']==131 and (s.arm.run/trace).read_bytes().splitlines()==(root/'R04S101'/trace).read_bytes().splitlines()[:131]
    s.source='deterministic'
    x=q['world_m'][0]
    changed=dict(down,xyz_m=[x,*down['xyz_m'][1:]])
    s.event('counterfactual',origin='R04S101',prefix=131,source_point=q,original=down,changed=changed)
    def act(cid,name,params):
        a=s.actor(cid,name,params)
        print(cid,a['status'],a.get('reason'),flush=True)
        return a['status']=='motion_completed' and not s.unknown and not s.current()['locked']
    if not act('adjust','move',changed):return
    if not act('grasp','gripper',close):return
    if not s.current()['contact_checks']['opposed_recent']:return
    # Independent new goal; never reproduce the unverified S101 dispatch.
    up=dict(changed,xyz_m=[x,-.0497,.095])
    if not act('lift_new','move',up):return
    if tag=='R04S121':
        act('hold','maintain_pose',dict(reference='last_target',steps=12))
        return
    if not act('transfer','move',dict(up,xyz_m=[x+.03,-.0497,.095])):return
    act('landing','lower_until_support',dict(xyz_m=[x+.03,-.0497,.03],yaw_world_rad=0.))


if __name__=='__main__':control(sys.argv[1],run,Workspace,scene='R04C')
