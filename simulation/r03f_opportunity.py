"""Matched, confirmed FS33 tool history. No prior answer or evaluation in the branch."""
import json
from r03f_evidence import events,root
from r03f_free import Meter,Agent,config,pins,TASK
from r01_a11 import opening,_trial_loop
from r03f_agent import RULE
from r01_short import view
from r03e_wire import audit

PARENT='FS33'
EXTRA=6

class WindowEnd(Exception):pass

class Continued(Agent):
    def prepare_context(self,payload,spent):
        messages=payload['messages']
        if len(messages)<3 or messages[1]!=self.prior[1]:raise ValueError('task')
        turn=1+sum(m['role']=='assistant' for m in messages)
        if turn>EXTRA:raise WindowEnd
        # Reuse the verified opening, never request an image from a motion receipt.
        full=[messages[0],*self.prior[1:],*messages[3:]]
        prepared=super().prepare_context(dict(payload,messages=full),self.prior_cost+spent)
        system=prepared['messages'][0]
        if system['content'].count(RULE)!=1:raise ValueError('system')
        system['content']=system['content'].replace(RULE,
            'Twenty tool-capable responses are complete. You have up to six more decision responses with tools or a final answer. Time, token and physical limits still apply.')
        if turn==1 and not any(m.get('tool_call_id')==self.final_receipt and
            json.loads(m['content']).get('physical_feedback',{}).get('stop')=='contact_candidate'
            for m in prepared['messages']):raise ValueError('no delivery')
        return prepared
    terminal_report=False

def replay(s,task,*,parent=PARENT):
    if parent not in (PARENT,'FS46'):raise ValueError('unregistered')
    carry=parent=='FS46'
    slots=26 if carry else 20
    d=root/parent
    old=events(parent)
    if old[-1]['kind']!='end' or old[-1]['locked'] or old[-1]['unknown']:raise ValueError('source stopped')
    audit_rows=list(map(json.loads,(d/'control/audit.jsonl').read_bytes().splitlines()))
    if any(a['error'] or a['errors'] or a['receipt']['status']!='segment_finished' for a in audit_rows):
        raise ValueError('source incomplete')
    samples=iter(x for x in old if x['kind']=='sample')
    receipts={x['call_id']:x['result'] for x in old if x['kind']=='receipt'}
    ids={}
    def sample():
        x=next(samples)
        import hashlib
        if any(hashlib.sha256(s.arm.data[k].tobytes()).hexdigest()!=h for k,h in x['hashes'].items()):
            raise ValueError('capture mismatch')
        ids[x['snapshot_id']]=s.snapshot['snapshot_id']
        return view(s)
    s.source='replay'
    s.prior=opening(s,task)
    if s.prior[2]!=sample():raise ValueError('opening mismatch')
    turns=audit(parent)['turns']
    s.prior_cost=sum(x['tokens'] for x in turns[:slots])
    s.trial_tokens-=s.prior_cost
    if len(turns)!=slots+1 or turns[slots]['tool_count']!=0:raise ValueError('not capped')
    for i in range(1,slots+1):
        choice=json.loads((d/f'{i}.response').read_bytes())['choices'][0]
        m=choice['message']
        for c in m['tool_calls']:
            f=c['function']
            if not (carry and f['name'] in ('detail','move','maintain_pose')) and f['name'] not in ('surface_point','hand_geometry','hand_relation','preview_move',
                                 'execute_plan','observe','gripper','lower_until_support'):raise ValueError('unsupported replay')
            args=json.loads(f['arguments'])
            if 'snapshot_id' in args:
                prev=args['snapshot_id']
                f['arguments']=f['arguments'].replace(prev,ids[prev])
        s.prior.append(m)
        for cid,name,a in s.parse_calls(choice,s.snapshot,spatial=s.spatial_reads):
            r=s.actor(cid,name,a)
            if (s.unknown or s.current()['locked'] or r['status']!=receipts[cid]['status']
                or r.get('reason')!=receipts[cid].get('reason')):raise RuntimeError('replay changed')
            s.prior.append(dict(role='tool',tool_call_id=cid,content=json.dumps(r)))
            if name=='observe':s.prior.append(sample())
            if carry and getattr(s,'extra',None):
                if name!='detail':raise ValueError('unexpected image')
                original=json.loads((d/f'{i+1}.wire.refs').read_bytes())['messages'][len(s.prior)]
                import hashlib
                url=s.extra['content'][-1]['image_url']['url']
                key=hashlib.sha256(url.split(',',1)[1].encode()).hexdigest()
                if not original['content'][-1]['image_url']['url'].endswith('@R02PNG'+key+'@'):
                    raise ValueError('detail mismatch')
                s.prior.append(s.extra)
                s.extra=None
    path='evaluation/trace.jsonl'
    if (next(samples,None) is not None or (d/path).read_bytes()!=(s.arm.run/path).read_bytes()
        or (not carry and r['physical_feedback']['stop']!='contact_candidate')
        or (carry and (name!='observe' or r['status']!='read' or s.current()['steps']!=109))):raise RuntimeError('unmatched')
    s.final_receipt=cid
    s.event('matched_prefix',parent=parent,steps=s.current()['steps'],prior_cost=s.prior_cost,
            prior_turns=slots,extra=4 if carry else EXTRA,reference_ids=ids)
    s.source='self'

if __name__=='__main__':
    pins()
    task=TASK.replace('tall orange-red bottle with the light gray cap','blue cube')
    b=Meter(config('E02',paced=True))
    try:
        s=Continued(b,'conditional')
        try:
            replay(s,task)
            try:_trial_loop(s,s.prior[:3],s.deadline,None,iter(()),slots=EXTRA)
            except RuntimeError as exc:
                if str(exc)!='no final within budget':raise
                s.event('window_end',turns=EXTRA)
        finally:s.close()
    finally:b.close()
