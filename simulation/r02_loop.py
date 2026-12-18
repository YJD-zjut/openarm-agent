"""G02 bounded read/decision continuation, one executor. No task evaluation input."""
import json,time,sys
from concurrent.futures import ThreadPoolExecutor
from r02_live import main,request,infer,sha
from r01_short import view
from harness01.context import compact

def clear(s):
    state=s.current()
    if s.unknown or state['locked'] or not state['contact_checks']['empty'] or state['status']!='confirmed':
        raise RuntimeError('unconfirmed handoff')
    return state

def trial(s,mode,*,prefix=None,reader=infer,report_slot=False,paired=False):
    run=s.arm.run
    s.source='replay'
    spent=0
    with ThreadPoolExecutor(1) as pool:
        f=pool.submit(reader,run) if mode=='D2' else None
        if prefix is None:
            r=s.actor('prefix','move',dict(frame='world',xyz_m=[.076,-.09,.2],yaw_world_rad=0))
        else:r=prefix(s)
        boundary=time.monotonic_ns()
        if r['status']!='motion_completed':
            raise RuntimeError('prefix stopped')
        if f is None:
            f=pool.submit(reader,run)
        for turn in range(1,5 if report_slot else 4):
            while mode!='D0' and not f.done():
                state=clear(s)
                if report_slot:
                    # Spend only actual waiting steps. The writer reserves a complete
                    # segment separately when a motion is requested.
                    n=min(12,s.actor_limit-state['steps'])
                    if n<=0:
                        s.event('truncated',turn=turn,reason='no remaining physical wait')
                        return
                    s.source='deterministic'
                    idle=s.actor('hold'+str(state['steps']),'maintain_pose',dict(reference='last_target',steps=n))
                    if idle['status']!='motion_completed' or idle['steps']!=state['steps']+n:
                        raise RuntimeError('idle stopped')
                    continue
                if state['steps']+12+54>370:
                    raise TimeoutError('reserve successor')
                s.source='deterministic'
                idle=s.actor('idle'+str(state['steps']),'gripper',dict(command='open'))
                if idle['status']!='motion_completed' or idle['steps']!=state['steps']+12:
                    raise RuntimeError('idle stopped')
            c=f.result()
            state=clear(s)
            spent+=c['spent']
            wire=json.loads((run/f'{turn}.wire').read_bytes())
            response=json.loads((run/f'{turn}.response').read_bytes())
            s.event('candidate_link',turn=turn,first_boundary_ns=boundary,
                    handoff_steps=state['steps'],**c)
            s.delivery(wire,response)
            msg=response['choices'][0]['message']
            if not c['call']:
                s.event('answer',turn=turn,text=msg['content'])
                return
            if turn==4:
                s.event('declined',turn=turn,reason='report only')
                return
            calls=[c['call']]+c.get('extra_reads',[])
            if len(calls)>1:
                from r02_live import reads_or_single
                if not paired or calls!=reads_or_single(response['choices'][0]):
                    raise RuntimeError('unbound reads')
            if any(cid in s.seen or name not in ('observe','read_body_state','move')
                   or (name=='move' and args.get('frame')!='world') for cid,name,args in calls):
                s.event('declined',turn=turn,reason='identity_or_scope')
                return
            s.source='self'
            replies=[]
            sample=None
            for cid,name,args in calls:
                result=s.actor(cid,name,args)
                s.event('handoff',turn=turn,tool=name,status=result['status'],steps=s.current()['steps'])
                if result['status'] not in ('read','motion_completed','not_started'):return
                if len(calls)>1 and clear(s)['id']!=state['id']:raise RuntimeError('read state changed')
                replies.append(dict(role='tool',tool_call_id=cid,content=json.dumps(result)))
                if name=='observe' and result['status']=='read':sample=cid
            if turn==3 and not report_slot:
                s.event('truncated',reason='decision budget')
                return
            clear(s)
            msgs=wire['messages']+[msg]+replies
            if sample:msgs.append(view(s))
            wire=compact(dict(wire,messages=msgs))
            if turn==3:
                wire.pop('tools',None)
                wire['messages'].append(dict(role='user',content='Report now using the available evidence, including any uncertainty. No more actions.'))
            info=dict(received=time.monotonic_ns(),receipt_id=sample or cid,sample_steps=s.current()['steps'])
            if len(replies)>1:info['receipt_ids']=[r['tool_call_id'] for r in replies]
            f=pool.submit(request,run,wire,info,turn+1,spent,paired=paired)

if __name__=='__main__':
    main(sys.argv[1],trial)
