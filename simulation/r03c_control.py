from r03c import run
def control(s):
    s.source='deterministic'
    assert s.actor('cal','camera_state',{})['status']=='read'
    r=s.actor('test','workspace',dict(key='a',code="""p=call('preview_move',frame='world',xyz_m=[.076,-.09,.20],yaw_world_rad=0)
if p['prediction']['peak']['palm']==0 and p['prediction']['peak']['finger']==0:
    call('follow_plan',ref=p['ref'],segments=4)
    for i in range(1):
        if call('read_body_state')['body']['contact_checks']['empty']:
            call('maintain_pose',reference='last_target',steps=12)
    result=call('read_body_state')['body']['eef']"""))
    print(r['status'],r['output'],s.current()['steps'])
    assert r['status']=='read' and s.current()['steps']==62
    s.actor('fresh','observe',{})
    assert not s.actor('check','inspect_plan',dict(ref='p1'))['fresh']
    assert s.actor('metric','surface_point',dict(snapshot_id=s.snapshot['snapshot_id'],camera='agentview',x=192,y=192))['status']=='read'
if __name__=='__main__':run(4102,control)
