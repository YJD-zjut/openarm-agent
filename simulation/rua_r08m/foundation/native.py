"""Opt-in Foundation native-tool transport. One Owner, no speculative controller calls."""
from time import monotonic_ns
import json
from pathlib import Path
import threading

from backend import put
from rua_r08f.runtime import Owner
from ._open_rua.scheduler import JobRegistry, ResourceScheduler
from .signals import exposure, observable, feedback
from .context import draft_wire, index, visual_wire
from .refusal import confirmed, notice


def query_state(s):
    # Non-public audit only. The solver may use scratch data or register
    # candidates. Neither is a dispatched operation or a simulation tick.
    return (s.snap, len(s.ops), s.locked, s.d.time, s.d.ctrl.tobytes(),
            s.d.qpos.tobytes(), s.d.qvel.tobytes())


# Bound.select -> measure: these refusals precede contact_ref issuance.
# Calibration and identity faults, registration or state mutations and writes
# retain their original isolation behaviour. See OF058.
_SELECTION_MISSES=frozenset({
    'stale_snapshot','inconsistent_patch','incomplete_patch','select_pixel_or_index',
    'invalid_or_occluded_pixel','pixel_box','expected finite 3-vector',
})


def call_or_refusal(actor, s, tool, args, events):
    """Preserve the owner when a checked read-only query has no solution.

    No class of exception by itself establishes that an execution did not
    happen. In particular this function never translates writer failures.
    """
    if tool=='visible_regions' and tool not in actor.writes:
        # OF060. Match the exact non-mutating predicate in General.call.
        # Do not catch an exception inside the vision backend itself.
        before=query_state(s)
        try:
            s.current(args['snapshot_id'])
        except ValueError as exc:
            if s.locked or str(exc)!='stale_snapshot' or before!=query_state(s):
                raise
            return dict(error='stale_snapshot',status='rejected',dispatched=False,
                        executed=False,validation_stage='read_only_query')
    select=tool=='select_contact'
    if tool in actor.writes or not (select or tool in ('prepare_grasp_preview','check_motion','plan_center')):
        return actor.call(s, tool, args, events)
    before=query_state(s)
    if select:
        targets=tuple(s.targets)
    try:
        return actor.call(s, tool, args, events)
    except ValueError as exc:
        if s.locked or before!=query_state(s):
            raise
        if select and (str(exc) not in _SELECTION_MISSES or tuple(s.targets)!=targets):
            raise
        # Public diagnostics only, as in study.run. No candidate is retried.
        return dict(error=str(exc)[:220], status='rejected', executed=False,
                    dispatched=False, validation_stage='read_only_query')


def possible_calls(message):
    return [dict(call_id=v['id'],tool=v['function']['name'],
                 raw_arguments=v['function']['arguments']) for v in message.get('tool_calls') or []]


def speculate(model, folder, turn, wire):
    # This worker receives immutable actor inputs. It cannot access the simulator,
    # the owner, the dispatch handler or offline evidence. No submission retry.
    put(folder/f'{turn}.request.json',wire)
    sent=monotonic_ns()
    try:
        result=model(wire)
        arrived=monotonic_ns()
        put(folder/f'{turn}.response.json',result)
        return dict(submit_ns=sent, reply_ns=arrived, response=result)
    except Exception as exc:
        return dict(submit_ns=sent,reply_ns=monotonic_ns(),uncertain=type(exc).__name__)


class Native:
    def __init__(self,sim,actor,model,ev):
        self.sim,self.actor,self.model,self.ev=sim,actor,model,ev
        self.owner=Owner(sim.run.name,self.emit)
        self.registry=JobRegistry()
        self.queue=ResourceScheduler(self.registry,max_parallel=1)
        self.active=None
        self.future=None
        self.terminal=None
        self.pending=[]
        self.job=None
        self.receipts={}
        self.issued={}
        self.events=(sim.run/'runtime.jsonl').open('x')
        self.mode=actor.initial_feedback
        self.window=actor.initial_context
        self.timeline=None
        if getattr(actor,'streamed',False):
            from .timeline import Timeline
            self.timeline=Timeline(sim)
            sim.sample_settling=True
        self.emit('native_started',mode=self.mode,context=self.window,stream=self.timeline is not None)
        sim.on_progress=self.progress

    def emit(self,event,**data):
        row=dict(event=event,run=self.sim.run.name)
        row.update(data)
        row.setdefault('host_ns',monotonic_ns())
        self.events.write(json.dumps(row,allow_nan=False)+'\n')
        self.events.flush()

    def prepare(self,i,data,hist):
        self.instructions=[m['content'] for m in hist if m['role']=='user' and isinstance(m['content'],str)]
        if self.window=='index':
            data=dict(data,messages=index(hist))
        elif self.window=='compact':
            from .context import scan
            data=dict(data,messages=scan(hist,self.receipts))
        elif self.window in ('archive','series'):
            from rua_r08f.prior import archive
            data=dict(data,messages=archive(hist,self.receipts,keep_series=self.window=='series'))
        elif self.window=='journal':
            from rua_r08f.journal import project as journal
            data=dict(data,messages=journal(hist,self.receipts))
        elif self.window=='full':
            data=dict(data,messages=hist)
        self.primary={k:v for k,v in data.items() if k!='messages'}
        self.emit('prepared',turn=i,context=self.window,pending=[p['draft_turn'] for p in self.pending])
        return data

    def infer(self,i,wire):
        self.emit('actor_submit',turn=i)
        r=self.model(wire)
        self.emit('actor_reply',turn=i,rid=r.get('client_request_id'))
        return r

    def decline(self,i,r,kind):
        if (self.terminal or self.owner.isolated or self.sim.locked or
                self.active is not None or not confirmed(self.model,r)):
            return False
        self.emit('parser_refusal',turn=i,rid=r['client_request_id'],kind=kind,
                  dispatched=False,substituted=False,automatic_resubmission=False)
        # BoundService kept a block for every error. Only this known, complete
        # parse refusal closes one request without ending the whole session.
        self.model.blocked=False
        return True

    def rejected_output(self,i,r,hist):
        if not self.decline(i,r,'actor'):
            return False
        hist.append(dict(role='user',content=[dict(type='text',text=notice(r))]))
        return True

    def accept(self,i,msg):
        self.retire(turn=i,calls=possible_calls(msg),reason='new_decision')

    def retire(self,*,turn,calls,reason):
        for p in self.pending:
            for candidate in p['calls']:
                if not self.owner.withdraw(candidate['call_id']):
                    raise RuntimeError('unexpected draft ownership')
            self.emit('draft_closed',turn=turn,draft_turn=p['draft_turn'],reason=reason,
                      proposals=p['calls'],decision=calls,causal_effect=None)
        self.pending.clear()

    def deferred(self):
        # Delayed reference: identical request and sampling; only launch time changes.
        return self.mode=='serial' or (self.mode=='visual' and
                                       getattr(self.actor,'defer_visual',False))

    def progress(self):
        x=self.active
        if x is None:
            return
        s=self.sim
        if not s.ops or s.ops[-1]['operation_number']!=x['operation']:
            return
        if self.timeline and s.d.time<=x.get('last_s',x['start_s']):
            return
        x['last_s']=float(s.d.time)
        # Called only after the original controller and all checks returned for
        # this physical step. No sleeping, handshakes or additional integration.
        x['last_ns']=monotonic_ns()
        if 'first_ns' not in x:
            x.update(first_ns=x['last_ns'],attempt=s.ops[-1]['attempt_id'])
        if self.mode not in ('live','serial','visual','samples'):
            return
        st=s.stages[-1] if s.stages else {}
        stream=self.timeline
        extra='capture' in x
        if stream is not None:
            if s.d.time+1e-10 < x.get('next_s',x['start_s']+stream.period):
                return
            x['next_s']=float(s.d.time)+stream.period
        elif (extra or 'duration_ms' not in st or st['initial_time']<x['start_s'] or
                (s.d.time-st['initial_time'])*2000<st['duration_ms']):
            return
        try:
            label=st.get('label','motion') if st.get('initial_time',-1)>=x['start_s'] else 'motion'
            meta,pics=exposure(s,x['cid'],x['attempt'],label,
                cameras=('d415',) if extra else ('d415','d435'),
                observer=stream.measure if stream else None)
            if stream:
                self.samples.append(meta['public'])
            if extra:
                self.emit('stream_exposure',**meta)
            else:
                x['capture']=meta['public']
                self.emit('early_exposure',**meta)
                self.early_images=pics
            sample=meta['public']
            if self.mode=='visual' and getattr(self.actor,'watch_visual',False):
                if 'proposal_source' in x:
                    return
                from rua_r08f.spot import nominate, images
                hits=nominate(sample.get('reprojected'))
                if not hits:
                    return
                pics=images(s.run,stream.anchor,sample,pics)
                x['proposal_source']=sample
                self.emit('surface_read',cid=x['cid'],source=sample['evidence_id'],
                          snapshot=sample['reprojected']['snapshot'],patches=hits)
            elif extra or self.mode=='samples':
                return
            make=visual_wire if self.mode=='visual' else draft_wire
            self.future=make(self.primary,self.instructions,x['tool'],x['args'],sample,pics)
            # Only the isolated desktop read-side may use its alternate profile.
            # A draft is a separate inference. Keep the actor's effort, prompt
            # and complete image history, including the two images here.
            if self.mode=='visual' and getattr(self.actor,'light_visual',False):
                self.future=dict(self.future,reasoning_effort='none')
            if not self.deferred():
                self.enqueue()
        except Exception as exc:
            # Failure of an optional sensor is not a controller failure.
            x['reader_error']=type(exc).__name__
            self.emit('early_unavailable',cid=x['cid'],error=type(exc).__name__)

    def enqueue(self):
        if self.job is not None or self.future is None:
            raise RuntimeError('invalid speculative ownership')
        i=len(self.ev['requests'])
        job=self.registry.create('propose_native',dict(turn=i,cid=self.active['cid']),'vlm')
        self.job=job
        self.emit('draft_submitted',turn=i,cid=self.active['cid'],scheduler=job.job_id)
        # No lambda closing over the owner or mutable control state.
        from functools import partial
        self.queue.submit(job,partial(speculate,self.model,self.sim.run,i,self.future),
                          concurrency='exclusive')
        self.future=None

    def join(self,x,end):
        job=self.job
        if job is None:
            return None
        self.registry.wait(job.job_id)
        self.job=None
        i=job.arguments['turn']
        if i!=len(self.ev['requests']):
            raise RuntimeError('wire sequence mismatch')
        result=job.result or {}
        if job.status!='succeeded' or 'response' not in result:
            self.terminal='delivery_unknown'
            self.ev['requests'].append(dict(source='proposal',response_received=False,
                error=job.error or result.get('uncertain'),s=(monotonic_ns()-job.created_mono_ns)*1e-9))
            self.emit('draft_unknown',turn=i,cid=x['cid'],error=self.terminal)
            return None
        r=result['response']
        self.ev['requests'].append(dict(source='proposal',s=(result['reply_ns']-result['submit_ns'])*1e-9,
                                         usage=r.get('usage')))
        reason=self.actor.failure(r)
        self.emit('draft_reply',turn=i,cid=x['cid'],failure=reason,rid=r.get('client_request_id'),
                  submit_ns=result['submit_ns'],reply_ns=result['reply_ns'],join_ns=monotonic_ns(),
                  before_return=result['reply_ns']<=end,before_last_step=result['reply_ns']<=x['last_ns'])
        if reason:
            if reason=='format_error' and self.decline(i,r,'proposal'):
                return dict(draft_turn=i,source=x.get('proposal_source',x['capture']),status='parser_refusal_not_dispatched')
            self.terminal=reason
            return None
        msg=r['choices'][0]['message']
        item=dict(draft_turn=i,calls=possible_calls(msg),text=msg.get('content'),
                  source=x.get('proposal_source',x['capture']),ready_before_last_step=result['reply_ns']<=x['last_ns'],
                  status='Provisional only, never dispatched. Historical sample. Your next decision supersedes it.')
        self.pending.append(item)
        return item

    def invoke(self,i,cid,tool,args,*,origin='native'):
        s=self.sim
        write=tool in self.actor.writes
        x=dict(turn=i,cid=cid,tool=tool,args=args,start_s=s.d.time,operation=len(s.ops)+1)
        if write:
            self.active=x
            self.samples=[]
            self.early_images=None
        def dispatch(key,name,a):
            value=call_or_refusal(self.actor,s,name,a,self.ev)
            status=value.get('status')
            unknown=self.actor.unknown(value)
            if unknown:
                status='unknown'
            elif not status:
                status='rejected' if value.get('error') or value.get('dispatched') is False else 'returned'
            return dict(status=status,execution=value.get('attempt_id'),value=value)
        receipt=None
        try:
            entry=self.owner.invoke(cid,tool,args,dispatch,origin=origin,snapshot=s.snap,read_only=not write)
            receipt=entry['value']
        finally:
            end=monotonic_ns()
            self.active=None
            if write:
                x.update(returned_ns=end,returned_s=s.d.time)
                self.emit('motion_interval',**x)
                if not self.deferred():
                    self.future=None
                if self.future is not None and receipt is not None and not (
                        s.locked or self.owner.isolated):
                    self.active=x
                    try:
                        self.enqueue()
                    finally:
                        self.active=None
                self.future=None
        value=observable(receipt)
        stream=self.timeline
        if stream and tool in ('get_robot_state','get_robot_snapshot') and 'tcp_position_base_m' in value:
            value['from_origin']=stream.from_origin(value['tcp_position_base_m'])
            if tool=='get_robot_snapshot' and value.get('snapshot_id'):
                try:
                    stream.observe(s,value)
                except (KeyError,IndexError,TypeError,AttributeError,ValueError) as exc:
                    self.emit('anchor_unavailable',cid=cid,error=type(exc).__name__)
        if write:
            bound=bool(not self.owner.isolated and x.get('attempt') and s.ops and
                        s.ops[-1]['attempt_id']==x['attempt']==receipt.get('attempt_id') and
                        len(s.ops)==x['operation']==receipt.get('operation_number') and
                        s.ops[-1]['status']==receipt.get('status'))
            if bound:
                value['motion_readback']=feedback(s,s.ops[-1])
                if stream:
                    value['from_origin']=stream.from_origin(value['motion_readback']['observed_end']['tcp_base_m'])
                    if self.samples and not s.locked:
                        value['sequence']=stream.sequence(self.samples,stream.period)
                if self.mode!='off' and not s.locked:
                    try:
                        meta,images=exposure(s,cid,x['attempt'],'after_return',
                                             observer=stream.measure if stream else None)
                        self.emit('end_exposure',**meta)
                        value['feedback_end']=meta['public']
                        value['_feedback_images']=images
                    except Exception as error:
                        self.emit('end_unavailable',cid=cid,error=type(error).__name__)
                if self.early_images and not s.locked:
                    value['feedback_during']=x['capture']
                    early=[dict(z,text='in motion '+z['text']) if z['type']=='text' else z
                           for z in self.early_images]
                    value['_feedback_images']=early+value.get('_feedback_images',[])
            self.early_images=None
            draft=self.join(x,end)
            if draft and bound and not s.locked:
                value['uncommitted']=draft
            if not bound and x.get('attempt'):
                self.owner.isolated=True
                value['execution_unknown']=True
                self.emit('unbound_execution',cid=cid)
        if self.window=='journal':
            self.issued[cid]=dict(tool=tool,arguments=json.loads(json.dumps(args,allow_nan=False)))
        self.receipts[cid]={k:v for k,v in value.items() if not k.startswith('_')}
        return value

    def close(self):
        if self.job is not None:
            self.join(self.job.arguments | dict(last_ns=0),0)
        self.retire(turn=None,calls=[],reason='episode_closed')
        unfinished=self.queue.close()
        self.emit('scheduler_closed',unfinished=unfinished,isolated=self.owner.isolated,terminal=self.terminal)
        self.events.close()
        self.sim.on_progress=None
