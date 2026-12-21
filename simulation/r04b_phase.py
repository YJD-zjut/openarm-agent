"""Fresh deterministic comparisons. Only the confirmed motion prefix is replayed."""
import sys,json
from r04b_tasks import Tasks,root
from r03g_probe import control
from r03e_prefix import replay,issue

def run(s,tag):
    z,high=replay(s,'ES10')
    s.source='deterministic'
    high=[high[0]-.06,*high[1:]]
    issue(s,'transfer','move',frame='world',xyz_m=high,yaw_world_rad=0.)
    parent,offsets={'R04S251':('R04S214',[.002,0.]),'R04S252':('R04S145',[0.])}[tag]
    for i,dz in enumerate(offsets):
        issue(s,'land'+str(i),'lower_until_support',xyz_m=[*high[:2],z+dz],yaw_world_rad=0.,
              motion_criteria={'position_m':.0005,'rotation_rad':.045})
    k=s.current()['steps']
    trace='evaluation/trace.jsonl'
    assert k==(116 if tag=='R04S251' else 109)
    assert (root/parent/trace).read_bytes().splitlines()[:k]==(s.arm.run/trace).read_bytes().splitlines()
    row=json.loads((s.arm.run/'control/audit.jsonl').read_bytes().splitlines()[-1])
    proof=row['table_phases']
    s.event('phase_check',parent=parent,steps=k,proof=proof)
    cmd=dict(command='open',release_control='zero_increment',release_continuity='supported_open')
    if tag=='R04S251':
        assert proof['terminal_position'] and not proof['dispatch_table']
        # Never resend an unknown command. Check preflight in isolation only.
        try:s.prepare_motion('gripper',cmd,s.current())
        except ValueError as e:
            assert 'dispatch table' in str(e)
            s.event('preflight_only',reason=str(e))
        else:raise RuntimeError('unexpected eligibility')
        assert s.actor('read','read_body_state',{})['status']=='read' and s.current()['steps']==k
        return
    assert proof['terminal_position'] and proof['dispatch_table']
    issue(s,'open','gripper',**cmd)
    assert s.current()['contact_checks']['empty']
    issue(s,'away','move',frame='world',xyz_m=high,yaw_world_rad=0.)
    issue(s,'tail','maintain_pose',reference='last_target',steps=12)
    assert (root/parent/trace).read_bytes()==(s.arm.run/trace).read_bytes()

if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    control(sys.argv[1],run,Tasks)
