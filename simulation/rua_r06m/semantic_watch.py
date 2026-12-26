"""Optional research subscription. The reader only sees published files, never the physics writer."""
import json
from copy import deepcopy
from pathlib import Path
from threading import Condition, Event, Lock, Thread
from time import monotonic_ns
from types import SimpleNamespace
from uuid import uuid4

from agent import spec
from .body_view import BodyView
from .openarm_feed import OpenArmFeed
from .probability_regions import segment_observation


class _CancelledBeforeSubmit(Exception):
    pass


class _CameraFeed(OpenArmFeed):
    """Filter only the automatic unary query, never change native revision IDs."""
    def __init__(self,run,reference,views,camera,emit):
        if camera not in views or not set(views)<={'d415','d435'}:
            raise ValueError('camera not subscribed')
        self.subscribed=tuple(views)
        self.cursor=0
        self.notify=emit
        # Native revision gaps are reported before filtering, not between
        # consecutive selected frames where another camera can interleave.
        def selected(kind,**fields):
            if kind!='gap':emit(kind,**fields)
        super().__init__(run,reference,(camera,),selected,live_after_ns=monotonic_ns())

    def add(self,event):
        n=event['revision']
        if (type(n)!=int or n<=self.cursor or event['run']!=self.run.name or
                event['reference']!=self.reference or event['camera'] not in self.subscribed):
            raise ValueError('unexpected native publication')
        if n>self.cursor+1:
            self.notify('gap',reference=self.reference,first=self.cursor+1,last=n-1)
        if event['camera'] in self.views:
            super().add(event)
        else:
            self.notify('not_requested',reference=self.reference,revision=n,camera=event['camera'])
        self.cursor=n


class Reader:
    def __init__(self,run,reference,views,camera,description,predictor,store):
        self.key=uuid4().hex
        self.run=Path(run)
        self.reference=reference
        self.camera=camera
        self.description=description
        self.store=store
        self.predictor=predictor
        self.lock=Lock()
        self.changed=Condition(self.lock)
        self.ended=False
        self.stop=Event()
        self.rows=[]
        self.error=None
        self.feed=_CameraFeed(self.run,reference,views,camera,self.emit)
        self.thread=Thread(target=self.loop,name='region-'+self.key)
        self.emit('attach',camera=camera,description=description,reference=reference)
        self.thread.start()

    def emit(self,kind,**fields):
        with (self.run/(self.key+'.semantic.jsonl')).open('a') as f:
            print(json.dumps(dict(kind=kind,ns=monotonic_ns(),**fields),allow_nan=False),file=f)

    def loop(self):
        try:
            while not self.stop.is_set():
                self.feed.poll()
                item=self.feed.box.take()
                if item is None:
                    self.stop.wait(.01)
                    continue
                if self.stop.is_set():
                    self.feed.box.finish(item['seq'],dict(cancelled_before_analysis=True))
                    break
                p=item['source']
                obs=self.feed.observation(p,self.camera)
                view=p['views'][self.camera]
                archive=dict(source_kind='recorded_view',camera=self.camera,
                             reference=self.reference,revision=view['revision'])
                start=monotonic_ns()
                try:
                    regions=segment_observation(obs,self.description,
                        predictor=lambda *args:self.predictor(self.stop,*args))
                except _CancelledBeforeSubmit:
                    self.feed.box.finish(item['seq'],dict(cancelled_before_analysis=True))
                    break
                end=monotonic_ns()
                meta=self.store(SimpleNamespace(run=self.run),regions,archive,start,end)
                # A content ID may be shared by several calls, even across readers.
                row=dict(query_id=meta['query_id'],archive=archive,components=regions.count,
                         inference_request_id=regions.metadata.get('client_request_id'),
                         capture_sim_s=p['sim_s'],state_id=obs.identity.state_id,mode=p['mode'],
                         capture_ns=view['captured_ns'],published_ns=view['published_ns'],
                         inference_start_ns=start,inference_end_ns=end,available_ns=monotonic_ns(),
                         stop_requested=self.stop.is_set())
                self.feed.box.finish(item['seq'],row)
                with self.lock:
                    self.rows.append(row)
                    self.changed.notify_all()
        except Exception as exc:
            with self.lock:
                self.error=dict(kind=type(exc).__name__,detail=str(exc)[:240])
            self.emit('reader_error',error=self.error)
        finally:
            with self.changed:
                self.ended=True
                self.changed.notify_all()
            self.emit('end',completed=len(self.rows),stop_requested=self.stop.is_set())

    def read(self,after=0):
        with self.lock:
            if type(after)!=int or not 0<=after<=len(self.rows):
                raise ValueError('invalid cursor')
            result=dict(watch_id=self.key,reference=self.reference,camera=self.camera,
                        description=self.description,active=self.thread.is_alive(),error=self.error,
                        stopping=self.stop.is_set(),cursor=len(self.rows),rows=self.rows[after:],
                        action_authorization=None,executed=False,clock='local_monotonic',
                        meaning='Historical estimates only. Availability is not delivery. '
                                'Stopping does not cancel active inference or physical motion.')

        # Private rows are append-only. Copy after releasing the producer lock.
        return deepcopy(result)


class SemanticWatch(BodyView):
    """Use within a context, with a local resident predictor supplied by the caller."""
    def __init__(self,*,predictor,**kwargs):
        super().__init__(**kwargs)
        self.readers={}
        self.contexts={}
        self.storage=Lock()
        self.device=Lock()
        self.predictor=predictor

    def __enter__(self):
        return self

    def __exit__(self,*args):
        for reader in self.readers.values():reader.stop.set()
        for reader in self.readers.values():reader.thread.join()
        for ctx in self.contexts.values():ctx.consumer.thread.join()

    def _store(self,*args,**kwargs):
        with self.storage:return super()._store(*args,**kwargs)

    def segment_once(self,obs,description):
        def predict(*args):
            with self.device:return self.predictor(*args)
        return segment_observation(obs,description,predictor=predict)

    def _predict(self,stop,*args):
        with self.device:
            if stop.is_set():
                raise _CancelledBeforeSubmit
            return self.predictor(*args)

    def setup(self):
        cfg,api,task,budget=super().setup()
        text=dict(type='string',minLength=1)
        api.extend([
            spec('watch_regions','对已有活动相机订阅按描述异步分割，含最新已存帧。只读所选相机，繁忙时合并为最新一帧，全部原图仍可按原订阅回看。可选 motion_context 并发比较静止与刚性随手两种假设，不确认持物。无需移动。',
                 dict(reference=text,camera=dict(type='string',enum=['d415','d435']),description=text,motion_context=dict(type='boolean')),
                 ['reference','camera','description']),
            spec('read_region_watch','非阻塞读取此分割订阅在游标后的结果。用 query_id 调用 read_semantic_regions 看区域，原订阅可按 revision 取图。空列表不代表物体不存在。若订阅时启用 motion_context，另传 motion_after 从独立游标读取假设，0 为从头。',
                 dict(watch_id=text,after=dict(type='integer',minimum=0),motion_after=dict(type='integer',minimum=0)),['watch_id']),
            spec('end_region_watch','停止后台分割订阅的新增读取，已开始推理的工作可能稍后完成。保留结果，不停止相机或身体。',
                 dict(watch_id=text),['watch_id'])])
        return cfg,api,task,budget

    def call(self,sim,name,args,events):
        if name not in ('watch_regions','read_region_watch','end_region_watch'):
            try:return super().call(sim,name,args,events)
            finally:
                for reader in self.readers.values():
                    if reader.run==sim.run and getattr(sim.stream,'reference',None)!=reader.reference:
                        reader.stop.set()
        try:
            if name=='watch_regions':
                ref=args['reference']
                if getattr(sim.stream,'reference',None)!=ref or args['camera'] not in sim.watch_views:
                    raise ValueError('active camera subscription required')
                if not args['description'].strip():raise ValueError('empty description')
                if type(args.get('motion_context',False)) is not bool:raise ValueError('expected boolean')
                reader=Reader(sim.run,ref,sim.watch_views,args['camera'],args['description'],
                              self._predict,self._store)
                self.readers[reader.key]=reader
                if args.get('motion_context'):
                    from .motion_context import MotionContext
                    self.contexts[reader.key]=MotionContext(reader)
            else:
                reader=self.readers[args['watch_id']]
                if reader.run!=sim.run:raise ValueError('foreign run')
                if name=='end_region_watch':reader.stop.set()
            reply=reader.read(args.get('after',0))
            if name=='read_region_watch' and 'motion_after' in args:
                if reader.key not in self.contexts:raise ValueError('motion context not subscribed')
                reply['motion_context']=self.contexts[reader.key].read(args['motion_after'])
            return reply
        except (ValueError,KeyError,TypeError) as exc:
            return dict(error=str(exc),executed=False,action_authorization=None)
