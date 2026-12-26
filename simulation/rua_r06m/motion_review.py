"""Opt-in, read-only review of an OpenArm exposure inside one physical write.

One published state per explicit request, on the original subscription. The
reviewer gets a wire, never the simulator, the actor or evaluator. Only the
main decision maker can issue a new action, via the original body interface.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from threading import Event
from time import monotonic_ns
from uuid import uuid4
import json

from rua_r04.history import History
from rua_r05m.session_binding import fingerprint
from .openarm_feed import OpenArmFeed

REVIEW = dict(type='object', additionalProperties=False,
    description=('可选。让无动作权限的独立读图推理复核本次动作期间的一个实拍时刻。'
                 '使用已有订阅的全部视角；不改变本次动作或同轮其他调用。'
                 '动作结束才汇合，迟到意见标为历史。下一步由你另行决定。'),
    required=['reference','question'], properties=dict(
        reference=dict(type='string',minLength=1),
        question=dict(type='string',pattern=r'\S',description='复看问题，包含所需语境。'),
        draft=dict(type='string',description='可选，尚未派发的后继设想。不是动作指令。'),
        after_s=dict(type='number',minimum=0,description='取从动作入口起至少经过该仿真秒数后的首个新采样，默认0。无采样则不推理。')))


def save(path, obj):
    with path.open('x') as f:
        json.dump(obj, f, allow_nan=False, ensure_ascii=False)


def exposure(run, start, done):
    """Tail complete native publications only. Never coalesce an explicit read."""
    feed=OpenArmFeed(run,start['reference'],start['views'],lambda *a,**k:None,
                     live_after_ns=start['start_ns'])
    path=run/'stream.jsonl'
    with path.open('rb') as f:
        f.seek(start['offset'])
        while True:
            closed=done.is_set()
            mark=f.tell()
            line=f.readline()
            # An asynchronous explicit request may start reading *after* a
            # subsequent write. Never consume that suffix for this request.
            if done.is_set() and hasattr(done, 'stop_offset'):
                if mark >= done.stop_offset:return
                if f.tell() > done.stop_offset:raise ValueError('partial final publication')
            if not line.endswith(b'\n'):
                if closed:
                    if line:raise ValueError('partial publication')
                    return
                f.seek(mark)
                done.wait(.01)
                continue
            event=json.loads(line)
            if event['reference']!=feed.reference:raise ValueError('subscription replaced')
            feed.add(event)
            item=feed.box.take()
            if item is None:continue
            src=item['source']
            if (src['mode']!='after_attach' or src['absent'] or
                    src['state']['operation_count']!=start['operation']):
                raise ValueError('not a complete current operation exposure')
            if src['sim_s']<start['start_s']+start['request'].get('after_s',0.):
                feed.box.finish(item['seq'],'before_requested_time')
                continue
            revisions=[src['views'][cam]['revision'] for cam in start['views']]
            images=History.call(None,feed,'read_watch_images',
                                dict(reference=feed.reference,revisions=revisions),None)
            if images.get('error'):raise ValueError(images['error'])
            return src,images['_images']


def read_wire(request,src,pictures,profile):
    body=src['state']
    context=dict(question=request['question'],unexecuted_draft=request.get('draft'),
        sample={k:body[k] for k in ('frame','time_s','tcp_m','quat_xyzw','finger_contacts','finger_slides_m')})
    return dict(model='qwen4',temperature=0,reasoning_effort='low',profile=profile,tools=[],
        messages=[dict(role='system',content=(
            'OpenArm simulation. Read-only visual review. Answer the supplied question from the '
            'sample during an operation. Its outcome is unknown. No tool calls, execution or authorization.')),
            dict(role='user',content=[dict(type='text',text=json.dumps(context,ensure_ascii=False)),*pictures])])


def review(run,folder,start,done,client):
    """One model request at most. Failures never alter the body receipt."""
    record=dict(status='no_sample',review_id=start['review_id'],authorization=None)
    try:
        captured=exposure(run,start,done)
        if captured is not None:
            src,pictures=captured
            save(folder/'source.json',src)
            record.update(state=src['state']['state_id'],sample_s=src['sim_s'],
                          reference=src['reference'],evidence=src['evidence'],
                          revisions={k:v['revision'] for k,v in src['views'].items()},
                          capture_ns=src['capture_ns'],publication_ns=max(v['published_ns'] for v in src['views'].values()))
            wire=read_wire(start['request'],src,pictures,start['profile'])
            save(folder/'request.json',wire)
            if start['mode']=='serial':done.wait()
            if done.is_set() and not done.confirmed:
                record.update(status='prefix_unconfirmed')
            else:
                record.update(status='delivery_unknown',send_ns=monotonic_ns())
                reply=client(wire)
                record.update(reply_ns=monotonic_ns(),status='invalid_response')
                save(folder/'response.json',reply)
                record.update(usage=reply.get('usage'),client_request_id=reply.get('client_request_id'),
                              bridge_request_id=reply.get('bridge_request_id'))
                if reply.get('error'):
                    record.update(status='service_error',error=reply['error'],delivery=reply.get('delivery'))
                else:
                    from types import SimpleNamespace
                    from rua_g.open import Open
                    failure=Open.failure(SimpleNamespace(profile=start['profile'],ids=set()),reply)
                    if failure:raise ValueError(failure)
                    msg=reply['choices'][0]['message']
                    if (msg.get('role')!='assistant' or msg.get('tool_calls') or msg.get('function_call')
                            or not isinstance(msg.get('content'),str) or not msg['content'].strip()):
                        raise ValueError('expected text only')
                    record.update(status='opinion',text=msg['content'])
    except Exception as error:
        if record['status']=='no_sample':record['status']='observation_error'
        record.update(detail=type(error).__name__+': '+str(error)[:180])
    record['ready_ns']=monotonic_ns()
    save(folder/'review.json',record)
    return record


def matches(start,ops,result,locked):
    i=start['operation']
    if locked or len(ops)!=i or not result:return False
    op=ops[-1]
    return bool(op.get('tool')==start['tool'] and op.get('attempt_id') and
        op['attempt_id']==result.get('attempt_id') and
        op.get('operation_number')==result.get('operation_number')==i and
        op.get('status')==result.get('status')=='completed' and
        not any(r.get(k) for k in ('halted','partial','execution_unknown') for r in (op,result)))


def project(start,record,end):
    """Summary only. A late opinion remains historical, never an updated command."""
    meta=dict(review_id=start['review_id'],status=record['status'],
              attempt=end['attempt'],authorization=None,operation=start['operation'],
              prefix_confirmed=end['confirmed'],historical=True)
    if not end['confirmed'] or record['review_id']!=start['review_id']:
        return dict(meta,status='unbound')
    if record['status']!='opinion':return meta
    if (record['reference']!=start['reference'] or
            not start['start_ns']<=record['capture_ns']<=record['publication_ns']<=end['returned_ns']
            or not record['publication_ns']<=record['send_ns']<=record['reply_ns']<=record['ready_ns']
            or not start['start_s']<=record['sample_s']<=end['returned_s']):
        return dict(meta,status='unbound')
    return dict(meta,reference=start['reference'],revisions=record['revisions'],
                sample_s=record['sample_s'],state=record['state'],opinion=record['text'],
                ready_before_return=record['ready_ns']<end['returned_ns'],
                scope='Historical read-only opinion. Not current measurement, command or authorization.')


class MotionReview:
    """Use only in an explicitly enabled isolated study.run. No extra body writes."""
    def __init__(self,*,review_client,review_mode='overlap',**kwargs):
        if not callable(review_client) or review_mode not in ('overlap','serial'):
            raise ValueError('review client and mode required')
        self.review_client=review_client
        self.review_mode=review_mode
        super().__init__(**kwargs)

    def tools_for(self,sim,tools):
        result=deepcopy(super().tools_for(sim,tools))
        for tool in result:
            f=tool['function']
            if f['name'] in self.writes:
                f['parameters']['properties']['during_motion']=deepcopy(REVIEW)
        return result

    def validate_arguments(self,sim,name,args,tools):
        super().validate_arguments(sim,name,args,tools)
        if name in self.writes and 'during_motion' in args:
            from r04a_arguments import reject
            if getattr(sim.stream,'reference',None)!=args['during_motion']['reference']:
                reject('motion_review_requires_active_reference')

    def call(self,sim,name,args,events):
        if name not in self.writes or 'during_motion' not in args:
            return super().call(sim,name,args,events)
        command=dict(args)
        request=deepcopy(command.pop('during_motion'))
        if sim.locked or getattr(sim.stream,'reference',None)!=request['reference']:
            return dict(status='not_started',dispatched=False,error='motion_review_unavailable')
        # Attach before the only physics writer enters its original handler.
        key=uuid4().hex
        folder=sim.run/'motion-reviews'/key
        folder.mkdir(parents=True,exist_ok=False)
        done=Event()
        start=dict(review_id=key,run=sim.run.name,tool=name,command=fingerprint(command),
                   profile=self.profile,mode=self.review_mode,operation=len(sim.ops)+1,
                   offset=(sim.run/'stream.jsonl').stat().st_size,reference=request['reference'],
                   views=list(sim.watch_views),request=request,start_s=float(sim.d.time),start_ns=monotonic_ns())
        save(folder/'start.json',start)
        receipt=None
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(review,sim.run,folder,start,done,self.review_client)
            try:
                receipt=super().call(sim,name,command,events)
            finally:
                returned=monotonic_ns()
                # Never mask the writer's exception, or strand a serial reader.
                done.confirmed=False
                archive_error=None
                try:
                    end=dict(returned_ns=returned,returned_s=float(sim.d.time),
                             confirmed=matches(start,sim.ops,receipt,sim.locked),
                             attempt=(receipt or {}).get('attempt_id'))
                    save(folder/'return.json',end)
                    done.confirmed=end['confirmed']
                except Exception as error:
                    archive_error=type(error).__name__
                finally:
                    done.set()
            try:
                record=future.result()
                if not archive_error:
                    summary=project(start,record,end)
            except Exception as error:
                # The primary receipt remains authoritative.
                record=dict(status='review_error',detail=type(error).__name__)
                summary=dict(status='review_error',review_id=key,authorization=None)
            if archive_error:
                summary=dict(status='review_archive_error',review_id=key,authorization=None,
                             missing='return.json',error_type=archive_error)
        events.setdefault('motion_reviews',[]).append(dict(
            id=key,operation=start['operation'],status=record['status'],usage=record.get('usage'),
            client=record.get('client_request_id'),ready_ns=record.get('ready_ns'),
            returned_ns=returned,joined_ns=monotonic_ns(),
            **(dict(archive_error=archive_error) if archive_error else {})))
        return dict(receipt,motion_review=summary)
