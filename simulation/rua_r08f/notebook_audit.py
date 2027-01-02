"""Offline evidence binding for the isolated Panda workspace. No body or model."""
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
from rua_r05.exchanges import panda,unique
from rua_r06.reconcile import check
from .raw_stream import emitted
from .stream import unique as strict


def digest(value):
    return sha256(value.encode()).hexdigest()


def program_sources(root,events,job):
    """Bind all notebook components and compare their input to the raw stream."""
    def rows(k):
        return [v for v in events if v['kind']==k]
    def index(k,field):
        return unique(rows(k),field)
    marks={e['id']:i for i,e in enumerate(events)}
    check(len(marks)==len(events),'duplicate event')
    decisions=index('decision','id')
    seals={x['turn']:x for x in rows('stream_end')}
    streams=[x['response_id'] for x in seals.values()]
    check(len(set(streams))==len(streams),'duplicate response')
    attempt=json.loads(Path('runs/g-attempt-'+job.name).read_bytes())
    live=attempt['cell_runtime']=='live'
    menus={}
    task={}
    active=None
    queued=None
    for e in events:
        if e['kind'] in ('research_followup','current_user_task'):active=e['id']
        if e['kind']=='notebook_menu':
            check(queued is None and e['live']==live,'menu binding')
            queued=e
        if e['kind']=='preflight':
            task[e['turn']]=active
            if queued is not None:
                menus[e['turn']]=queued
                queued=None
    check(queued is None,'missing menu request')
    parents=index('program_open','parent')
    closed=index('program_closed','parent')
    prefix=index('prefix_sealed','parent')
    check(set(parents)==set(closed) and set(prefix)=={c for c,v in parents.items() if v['early']},
          'open or unsealed notebook')
    rpcs=index('notebook_rpc','child')
    retained=[
        x for x in rows('runtime_call') if x.get('origin')=='notebook']
    check([v['cid'] for v in retained]==list(rpcs),'component/owner coverage')
    own=unique(retained,'cid')
    ends=unique((v for v in rows('runtime_call') if v['cid'] in rpcs and v['stage']!='committed'),'cid')
    receipts=unique((v for v in rows('receipt') if v['call_id'] in parents),'call_id')
    links=unique((v for v in rows('component') if v['child'] in rpcs),'child')
    check(set(parents)==set(receipts) and set(rpcs)==set(ends)==set(links) and
          all(v['parent'] in parents for v in rpcs.values()),'missing owner, body or receipt')
    parts={(v['cid'],v['idx']):v for v in rows('stream_cell') if v['phase']=='statement'}
    inputs={}
    for t,menu in menus.items():
        w=json.loads((root/f'{t}.wire').read_bytes())
        check([f['function']['name'] for f in w['tools']]==['workspace'],'menu')
        lines=w['messages'][0]['content'].split('\n')[-len(menu['methods']):]
        methods=unique([json.loads(s) for s in lines],'name')
        check(list(methods)==menu['methods'] and menu['digest']==digest(json.dumps(methods,sort_keys=True)),
              'changed catalogue')
        inputs[t]=w
    result=[]
    for parent,entry in parents.items():
        turn=entry['turn']
        menu=menus[turn]
        msg=json.loads((root/f'{turn}.response').read_bytes())
        seal=seals[turn]
        choice,=msg['choices']
        call,=choice['message']['tool_calls']
        raw=call['function']['arguments']
        args=json.loads(raw,object_pairs_hook=strict)
        check(call['id']==parent and call['function']['name']=='workspace' and
              call['type']=='function' and set(args)=={'code','key'} and
              choice['finish_reason']=='tool_calls' and msg['id']==seal['response_id'] and
              entry['task']==task[turn] and seal['last_payload_ns']<=seal['finish_ns']<=seal['completed_ns'],
              'unbound final program')
        done=closed[parent]
        intent=decisions[entry['decision']]['intent']
        check(entry['early']==done['early']==intent['statement_prefix'] and
              intent['call_id']==parent and intent['name']=='workspace' and
              intent['args']['key']==args['key'] and args['code'].startswith(intent['args']['code'])
              and done['turn']==turn and entry['host_ns']<=done['host_ns'] and
              seal['collected_ns']<=done['host_ns'],'parent decision')
        names=[cid for cid,r in rpcs.items() if r['parent']==parent]
        children=receipts[parent]['result']['components']
        check(done['children']==names==[x['call_id'] for x in children] and
              marks[done['id']]<marks[receipts[parent]['id']],'child coverage')
        early=[v for v in names if rpcs[v]['live']]
        if entry['early']:
            final=prefix[parent]
            check(live and early and final['children']==early==names[:len(early)] and
                  final['turn']==turn and seal['collected_ns']<=final['host_ns']<=done['host_ns'],
                  'unsealed prefix')
        else:
            check(not early and args==intent['args'] and entry['host_ns']>=seal['collected_ns'],
                  'rebinding sealed source')
        for kid in children:
            cid=kid['call_id']
            rpc,link,issued,ret=rpcs[cid],links[cid],own[cid],ends[cid]
            check(link['parent']==entry['decision'] and link['tool']==rpc['tool']==kid['tool'] and
                  rpc['tool'] in menu['methods'] and rpc['args']==link['args'] and
                  kid['execution']==ret['execution'] and kid['status']==ret['receipt'] and
                  entry['host_ns']<=rpc['host_ns']<=issued['host_ns']<=ret['host_ns']<=done['host_ns'] and
                  rpc['turn']==turn,'changed component or receipt')
            a=rpc['live']
            if a is None:continue
            supplied,chunks=emitted(root/f'{turn}.sse',a['frame'],parent)
            mark=parts[parent,a['statement']]
            check(mark['outcome']=='yield' and mark['prefix'] and
                  mark['host_ns']<=rpc['host_ns'] and a['received_ns']<=rpc['host_ns'] and
                  a['response_id']==msg['id'] and raw.startswith(supplied) and
                  digest(supplied)==a['wire_sha'] and
                  digest(chunks[a['statement']])==mark['digest']==a['statement_sha'] and
                  ret['host_ns']<=prefix[parent]['host_ns'],'statement attribution')
            if cid==early[0]:
                check(''.join(chunks)==intent['args']['code'],'unseen parent code')
        later=inputs.get(turn+1)
        delivered=False
        if later:
            shown=[m for m in later['messages'] if m.get('tool_call_id')==parent]
            delivered=bool(shown)
            if delivered:
                row,=shown
                check(json.loads(row['content'])['components']==children,'altered feedback')
        result.append(dict(turn=turn,parent=parent,early=entry['early'],components=len(names),
             early_components=len(early),status=receipts[parent]['result']['status'],
             error=done['error'],present_next_notebook=delivered))
    return rpcs,seals,dict(mode=attempt['cell_runtime'],methods=sorted(set(len(v['methods']) for v in menus.values())),
                         parent_count=len(result),children=len(rpcs),
                         live_children=sum(bool(e['live']) for e in rpcs.values()),
                         method_use=Counter(e['tool'] for e in rpcs.values()),programs=result)


def motion_marks(root,events,ops,clock,rpcs,seals):
    from .episode_check import issued
    outer,_,_=issued(events)
    links=panda(events,ops)
    initial=next(e['state'] for e in events if e['kind']=='sample')
    marks={v['execution']:v for v in clock if v['kind']=='pacing_boundary'}
    samples={v['step']:v for v in clock if v['kind']=='sample'}
    inputs={v['step']:v for v in clock if v['kind']=='input'}
    check(len(samples)==len(inputs)==ops[-1]['end']-initial['steps'] and
          set(samples)==set(inputs),'sample coverage')
    dispatch=unique((e for e in events if e['kind']=='dispatch'),'execution')
    results=[]
    for op in ops[1:]:
        key=op['receipt']['execution']
        first,last=op['start'],op['end']
        start=marks[key]
        tick=dispatch[key]['wall_ns']
        check(first==start['step'] and tick<=start['ns'],'clock epoch')
        t,chain=outer(links[key]['call_id'])
        rpc=rpcs[chain[0]]
        check(rpc['host_ns']<=tick and rpc['turn']==t,'dispatch source')
        group=[samples[i] for i in range(first+1,last+1)]
        prev=start['ns']
        for s in group:
            u=inputs[s['step']]
            check(prev<=u['ns']<=s['ns'] and abs(s['sim']-u['sim']-.05)<1e-7,'physical sample')
            prev=s['ns']
        def gap(v):
            return max(v['jaw'])-min(v['jaw'])
        base=samples.get(first,initial)
        gap0=initial['gap_m'] if first==initial['steps'] else gap(base)
        out=dict(turn=t,cid=chain[0],via=rpc['tool'],execution=key,steps=[first,last],
                 status=links[key]['status'],streamed=bool(rpc['live']))
        for label in ('last_payload','completed'):
            deadline=seals[t][label+'_ns']
            before=[s for s in group if s['ns']<=deadline]
            out[label]=dict(dispatch_lead_ms=(deadline-tick)/1e6,samples=len(before),
                inputs=sum(inputs[s['step']]['ns']<=deadline for s in group),
                max_tcp_mm=max((math.dist(s['eef'],base['eef'])*1000 for s in before),default=0),
                max_gap_change_mm=max((abs(gap(s)-gap0)*1000 for s in before),default=0))
            check(not before or rpc['live'],'sample before sealed call')
        results.append(out)
    return results


def audit_idle_stop(events,ops,i,record):
    # Evidence only. This does not authorize interrupting an RPC or resuming the body.
    check(record['isolated'] is False and record['attempt']=='read-loop'
          and not events[-1]['unknown'] and not events[-1]['locked']
          and i==len(events)-2 and events[i]['kind']=='context_layout'
          and not any(e['kind'] in ('isolated','unverified_ack') for e in events),'not idle')
    dispatch=[e['execution'] for e in events if e['kind']=='dispatch']
    check(dispatch and dispatch[-1]==record['execution'] and
          dispatch==[o['receipt']['execution'] for o in ops[1:]] and
          dispatch==[e['execution'] for e in events if e['kind']=='g2_result'
                     and e.get('execution') and e.get('status')=='motion_completed'] and
          all(o['receipt']['status']=='segment_finished' for o in ops) and
          ops[-1]['end']==record['confirmed_steps'],'unaccounted physical operation')
    j=max(k for k,e in enumerate(events) if e['kind']=='g2_result' and e.get('execution'))
    pending=[e for e in events[j:] if e['kind']=='notebook_rpc']
    check(pending and all(e['tool'] in ('observe','preview_move','inspect_plan') for e in pending)
          and [e['cid'] for e in events if e['kind']=='runtime_call' and e['stage']=='committed']
          ==[e['cid'] for e in events if e['kind']=='runtime_call' and e['stage']=='returned']
          and [e['parent'] for e in events if e['kind']=='program_open']
          ==[e['parent'] for e in events if e['kind']=='program_closed'],'unclosed program')
    check(all(sum(e['kind']==k for e in events)==record['charged'] for k in
              ('charge','stream_send','stream_end','preflight')),'unclosed inference')


def interrupted_stop(events,ops,i,record):
    """A known segment end, not evidence of stopping or of a completed task."""
    check(record['isolated'] is True and events[-1]['locked'] is True
          and events[-1]['unknown'] is False and i==len(events)-2
          and not any(x['kind']=='unverified_ack' for x in events),'not a locked receipt')
    j,=[k for k,x in enumerate(events) if x['kind']=='isolated']
    row=events[j]
    check(row['physical_stop']=='not established' and j<i
          and not any(x['kind'] in ('dispatch','program_open','notebook_rpc') for x in events[j:]),
          'post-isolation dispatch')
    outer=row['receipt']
    inner=outer['output']['stop']
    part=outer['components'][-1]
    ids=[x['execution'] for x in events if x['kind']=='dispatch']
    results=[x for x in events if x['kind']=='g2_result' and x.get('execution')]
    check(ids and ids==[o['receipt']['execution'] for o in ops[1:]]
          ==[x['execution'] for x in results]
          and [x['status'] for x in results]==['motion_completed']*(len(ids)-1)+['interrupted']
          and all(o['receipt']['status']=='segment_finished' for o in ops)
          and all(not o['error'] for o in ops[:-1]),'unbound segments')
    op=ops[-1]
    check(outer['status']==inner['status']==part['status']=='interrupted'
          and results[-1]['cid']==part['call_id'] and part==outer['executed_components'][-1]
          and ids[-1]==outer['dispatched_executions'][-1]==inner['execution']==part['execution']
          and inner['reason']==part['reason']==op['error']=='endpoint_residual'
          and op['end']-op['start']==op['receipt']['steps']==54
          and op['end']==inner['steps']==inner['body']['steps']
          and inner['body']==outer['body'] and inner['body']['locked'] is True
          and inner['body']['status']=='confirmed','interruption evidence')
    check([e['cid'] for e in events if e['kind']=='runtime_call' and e['stage']=='committed']
          ==[e['cid'] for e in events if e['kind']=='runtime_call' and e['stage']=='returned']
          and [e['parent'] for e in events if e['kind']=='program_open']
          ==[e['parent'] for e in events if e['kind']=='program_closed']
          and all(sum(e['kind']==k for e in events)==record['charged'] for k in
                  ('charge','stream_send','stream_end','preflight')),'in-flight request')


def bind(root,events,ops,clock,job,unknown):
    check((job/'end').exists() and events[-1]['kind']=='end','missing termination evidence')
    code=int((job/'exit').read_text())
    interruption=None
    if code:
        # Researcher interruptions are never native termination or task completion.
        # Distinguish a physically unknown end from a fully reconciled idle stop.
        interruption=json.loads((job/'researcher-stop.json').read_bytes())
        i=next(i for i,e in enumerate(events) if e['id']==interruption['last_event'])
        reported=interruption['actor_report']
        reports=[] if reported is None else [reported]
        # The absence of a final answer must also be established independently.
        if unknown:
            idle=next(j for j in range(i-1,-1,-1) if events[j]['kind']=='isolated')
            check(not any(e['kind'] in ('dispatch','program_open') for e in events[idle:i+1])
                  and any(e['kind']=='isolated' for e in events[:i]),'isolation boundary')
        elif events[-1]['locked']:
            interrupted_stop(events,ops,i,interruption)
        else:
            audit_idle_stop(events,ops,i,interruption)
        check(interruption['phase']=='context_layout' and
              events[i]['id'].startswith(events[0]['id'].split('/')[0]+'/') and
              code==130 and interruption['signal']=='SIGINT' and
              interruption['invocation']==(job/'invocation').read_text().strip() and
              interruption['unit']=='evorua-'+job.name and
              events[i]['kind']==interruption['phase'] and
              [e['turn'] for e in events if e['kind']=='answer']==reports and
              [e['turn'] for e in events if e['kind']=='charge'][-1]==interruption['charged'] and
              not any(e['kind'] in ('preflight','runtime_call','dispatch','charge','stream_send')
                      for e in events[i+1:]),'unexplained or unbounded interruption')
    rpcs,seals,out=program_sources(root,events,job)
    out.update(process_exit=code,interruption=interruption)
    if unknown:
        from rua_r06.quarantine import audit_tail
        end=audit_tail(events,ops)['unknown']
        idx=next(i for i,e in enumerate(events) if e['id']==end)
        # Never use the terminal worker-only rows to complete a physical claim.
        events,ops=events[:idx]+[events[-1]],ops[:-1]
        clock=[x for x in clock if x.get('step',0)<=ops[-1]['end']]
        out['excluded_execution']=end
    out.update(code=(job/'code').read_text().strip(),invocation=(job/'invocation').read_text().strip(),
               motion=motion_marks(root,events,ops,clock,rpcs,seals),
               scope='Host SSE arrival times and measured controller samples only. Unknown tails excluded.')
    return rpcs,out
