"""No-gain feedback on a physically isolated archive. Never gates a query.

Adapted from StreamRUA runtime/brain.py's read-only streak and signature
check. Here receipts and returned images replace world and step privileges.
"""
from hashlib import sha256
import json
import re
from rua_r05.archive_prompt import restricted,LIMITED


def sensor_capture(value):
    """Normalize only delivery time on a bound Panda historical measurement."""
    if (not isinstance(value,dict) or value.get('status')!='read'
            or value.get('action_snapshot') is not False):return value
    s=value.get('source')
    if (not isinstance(s,dict) or s.get('body')!='Panda'
            or not re.fullmatch(r'[0-9a-f]{32}',str(s.get('run','')))
            or not re.fullmatch(r'sha256:[0-9a-f]{64}',str(s.get('evidence','')))
            or not all(type(s.get(k)) is int and s[k]>=0 for k in ('step','capture_ns','received_ns'))
            or s['capture_ns']>s['received_ns'] or type(s.get('sim_s')) not in (int,float)
            or not isinstance(s.get('state'),dict) or not isinstance(s.get('views'),dict)):
        return value
    return dict(value,source={k:v for k,v in s.items() if k!='received_ns'})


def current_replies(wire,*,capture_identity=False):
    """Only the current exchange, excluding the projected history index."""
    if not restricted(wire):return None
    msgs=wire['messages']
    start=next((i for i in reversed(range(len(msgs))) if msgs[i]['role']=='assistant'),None)
    if not start:return None
    queries=msgs[start].get('tool_calls') or []
    ids=[q.get('id') for q in queries]
    if not ids or not all(ids) or len(set(ids))!=len(ids):return None
    replies=[m for m in msgs[start+1:] if m['role']=='tool']
    if [m.get('tool_call_id') for m in replies]!=ids:return None
    keys=set()
    for q,r in zip(queries,replies,strict=True):
        value=json.loads(r['content'])
        if capture_identity and q.get('function',{}).get('name')=='sensor_history':
            value=sensor_capture(value)
        # last_receipt wraps exactly the existing isolation result.
        if (isinstance(value,dict) and set(value)=={'status','historical','record'}
                and value['status']=='read' and value['historical'] is True):
            value=value['record']
        text=json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)
        keys.add(('reply',sha256(text.encode()).hexdigest()))
    for m in msgs[start+1:]:
        if m['role']!='user' or not isinstance(m['content'],list):continue
        for item in m['content']:
            if item.get('type')=='image_url':
                keys.add(('image',sha256(item['image_url']['url'].encode()).hexdigest()))
            elif item.get('type')=='text':
                keys.add(('caption',sha256(item['text'].encode()).hexdigest()))
    return frozenset(keys)


class Reads:
    def __init__(self,*,capture_identity=False):
        self.capture_identity=capture_identity
        self.seen=set()
        self.streak=0

    def proposal(self,wire):
        keys=current_replies(wire,capture_identity=self.capture_identity)
        if not keys:return None
        return dict(keys=keys,repeated=self.streak+1 if keys<=self.seen else 0,
                    fresh=len(keys-self.seen))

    def commit(self,info):
        self.streak=info['repeated']
        self.seen.update(info['keys'])


def nested_dispatch(diagnostic):
    # Reuse the existing RetainLock projection. For a workspace, bind only
    # the last isolated action to its original receipt, never the entire code.
    r=diagnostic.get('receipt',{})
    tail=(r.get('components') or [{}])[-1]
    if r.get('status')=='interrupted' and diagnostic.get('physical_stop')=='not established':
        # A parent's summary is insufficient. Match the actual stop receipt,
        # final dispatched child and confirmed boundary, never program output text.
        if r.get('execution'):
            return dict(diagnostic,kind='isolated')
        out=r.get('output') or {}
        stop=out.get('stop') if isinstance(out,dict) else None
        if (isinstance(stop,dict) and tail.get('status')==stop.get('status')=='interrupted'
                and tail.get('call_id') and tail==(r.get('executed_components') or [None])[-1]
                and tail.get('execution')==stop.get('execution')
                ==(r.get('dispatched_executions') or [None])[-1]
                and tail.get('reason')==stop.get('reason') and r.get('body')==stop.get('body')
                and isinstance(stop.get('body'),dict)):
            return dict(diagnostic,kind='isolated',receipt=stop)
        return diagnostic
    if (r.get('status')=='unknown' and tail.get('status')=='unknown' and tail.get('transport')):
        child=tail['transport'][-1]
        if child.get('status')=='unknown' and child.get('execution'):
            return dict(receipt=child)
        return diagnostic
    one=(r.get('executed_components') or [{}])[-1]
    ex=one.get('execution')
    if (r.get('status')=='unknown' and not r.get('execution')
            and one.get('status')=='unknown' and ex and (r.get('components') or [{}])[-1]==one
            and (r.get('dispatched_executions') or [None])[-1]==ex):
        return dict(receipt=one)
    return diagnostic


def annotate(wire,info,diagnostic):
    # Keep every tool and the original exchange. No generic ban on looking
    # again and no inference about the outcome of an unknown action.
    from rua_r06.locked import project
    from rua_r06.interrupted import project as interrupted
    event=nested_dispatch(diagnostic)
    bound=project(wire,event)
    if bound is wire and event.get('kind')=='isolated':
        bound=interrupted(wire,event,include_residual=True)
    head,*tail=bound['messages']
    if head['role']!='system':return wire
    note=LIMITED+('Physical execution is isolated. Final motion and stopping are unverified.' if bound is wire else '')
    if info['repeated']:
        note+=(' In '+str(info['repeated'])+' consecutive replies the returned archive data '
               'already appeared in prior requests. Re-reading cannot create a later measurement. '
               'Report uncertainty in plain text if the archive is insufficient.')
    return dict(wire,messages=[dict(head,content=head['content']+'\n'+note),*tail])


class ArchiveProgress:
    """For the old diagnostic read menu only, with actual delivery acknowledgement."""
    def prepare_context(self,payload,spent):
        wire=super().prepare_context(payload,spent)
        if not (self.diagnostic and self.readonly):return wire
        from r01_v2_count import count
        from harness01.context import compact
        from r04b_window import room,SLACK,WINDOW
        if not hasattr(self,'archive_reads'):
            self.archive_reads=Reads(capture_identity=getattr(self,'capture_identity',False))
        info=self.archive_reads.proposal(wire)
        if info is None:return wire
        copy=annotate(wire,info,self.diagnostic)
        n=count(dict(compact(copy),max_tokens=4096))
        if n+4096+SLACK>WINDOW:return wire
        return dict(copy,max_tokens=room(n))

    def delivery(self,wire,response):
        super().delivery(wire,response)
        if (not self.diagnostic or not self.readonly or not response.get('choices')
                or response.get('error') or not hasattr(self,'archive_reads')):return
        info=self.archive_reads.proposal(wire)
        if info:
            self.archive_reads.commit(info)
            self.event('archive_delivery',fresh=info['fresh'],repeated=info['repeated'],
                       signatures=sorted(info['keys']))


def audit(tag='SF254',*,capture_identity=False):
    from .approach_review import sealed,check,lines,run_dir
    from pathlib import Path
    d=run_dir(tag)
    fixed=sealed(d,Path('rua_r08f')/tag[1:])
    events=lines(fixed(next(d.glob('?'*32+'.jsonl')).name))
    i=next(i for i,e in enumerate(events) if e['kind']=='isolated')
    accepted=[e for e in events[i:] if e['kind']=='delivery' and e['accepted_response']]
    turns=[e['turn'] for e in events[i:] if e['kind']=='charge']
    seen=Reads(capture_identity=capture_identity)
    rows=[]
    for t,delivery in zip(turns,accepted,strict=True):
        raw=fixed(f'{t}.wire').read_bytes()
        check(sha256(raw).hexdigest()==delivery['wire'],'delivery')
        wire=json.loads(raw)
        info=seen.proposal(wire)
        check(info is not None,'missing exchange')
        updated=annotate(wire,info,events[i])
        ex=nested_dispatch(events[i])['receipt']['execution']
        check(ex and ex in updated['messages'][0]['content'],'missing execution identity')
        check(updated['tools']==wire['tools'] and updated['messages'][1:]==wire['messages'][1:],
              'modified evidence')
        seen.commit(info)
        usage=json.loads(fixed(f'{t}.response').read_bytes())['usage']
        rows.append(dict(turn=t,fresh=info['fresh'],streak=info['repeated'],
                    tokens=usage['total_tokens'],visible_execution=ex in raw.decode(),isolated_notice='No further commands.' in raw.decode()))
    return dict(source=d.name,wires=len(rows),entire_exchange_seen=sum(r['streak']>0 for r in rows),
                repeated_request_tokens=sum(r['tokens'] for r in rows if r['streak']>0),
                missing_execution=sum(not r['visible_execution'] for r in rows),
                missing_notice=sum(not r['isolated_notice'] for r in rows),rows=rows,
                scope='Recorded wire evidence only. Re-reading may be useful. No estimated savings.')


if __name__=='__main__':print(json.dumps(audit(),indent=2))
