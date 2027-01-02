"""Opt-in physical time while waiting for the next decision after a loaded action.

Adapt the hold_step_while_idle scheduling pattern from StreamRUA 0517c9a4
(runtime/brain.py, MIT). No second writer. The SSE producer owns only bytes.
Use the actual servo tick, never extrapolate contacts or update a camera lease.
"""
import queue
import select
from threading import get_ident
from time import monotonic_ns
from .carry_change import CarryCell,STOP,SURFACE_STOP,AREA_STOP
from .settled_hold import step_idle

POLL_S=.020  # StreamRUA idle_ticker cadence, not a motion timeout or filter.


class IdleClock:
    def __init__(self,cell,now=monotonic_ns):
        self.cell=cell
        self.now=now
        self.thread=get_ident()
        self.elapsed_ms=0
        self.possible=False
        self.active=None

    def after(self,turn,name,receipt):
        c=self.cell
        if self.active:
            raise RuntimeError('overlapping idle windows')
        v=receipt.get('value') or {}
        if c.terminal or c.sim.locked or c.owner.isolated or v.get('execution_unknown'):
            return
        # Eligibility is inferred from the returned action, not from a
        # simulator payload, object id, load, force, or contact sensor.
        if name in c.actor.writes and v.get('attempt_id'):
            stages=v.get('stages') or []
            if 'release' in stages or 'open' in stages:
                self.possible=False
            elif (name=='execute_grasp_attempt' and v.get('status')=='completed' and 'lift' in stages
                  or name=='place_on_support' and v.get('reason') in (STOP,SURFACE_STOP,AREA_STOP) and stages[-1:]==['carry']):
                self.possible=True
        if not self.possible or c.sim.snap is not None or not receipt.get('id'):
            return
        self.active=dict(turn=turn,cid=receipt['id'],start_ns=self.now(),start_s=float(c.sim.d.time),
                         ticks=0,batches=0,max_lag_ns=0)
        c.emit('idle_started',**self.active)

    def tick(self,*,final=False):
        a,c=self.active,self.cell
        if a is None:return
        if (get_ident()!=self.thread or c.sim.snap is not None or c.active or c.owner.busy
                or c.owner.isolated or c.terminal or c.sim.locked):
            raise RuntimeError('invalid idle ownership')
        stamp=self.now()
        n=(stamp-a['start_ns'])//1_000_000-a['ticks']
        if n<0:raise RuntimeError('nonmonotonic idle clock')
        if n and (final or n>=round(1000*POLL_S)):
            try:
                step_idle(c,n)
            except ValueError as exc:
                if not c.sim.locked:raise
                # Keep draining the one committed response, forbid new dispatch.
                # Preserve the original body guard and actual last integration.
                c.stream.unknown=True
                c.terminal='safety_stop'
                a['guard']=str(exc)
            a['batches']+=1
            previous=a['ticks']
            a['ticks']=round((c.sim.d.time-a['start_s'])*1000)
            self.elapsed_ms+=a['ticks']-previous
            a['max_lag_ns']=max(a['max_lag_ns'],self.now()-a['start_ns']-a['ticks']*1_000_000)
        if final or c.sim.locked:
            self.active=None
            c.emit('idle_finished',**a,target_ns=stamp,end_ns=self.now(),end_s=float(c.sim.d.time))

    def observed(self,value):
        # No privileged payload information. Count only executed servo ticks
        # and keep the sensor's own timestamp, never substitute wall time.
        clock=dict(value['clock'],idle_integrated_ms=self.elapsed_ms,
                   note='待命时推理期间也可能推进仿真，累计待命积分见 idle_integrated_ms。'
                        '按采样时间判断，同刻重复取图不能补回过去的运动帧。')
        return dict(value,clock=clock)

    def wait_ready(self,source):
        # Do not touch or parse the HTTP/GPT response here.
        while self.active:
            self.tick()
            if not self.active or select.select([source],[],[],POLL_S)[0]:
                return

    def next_piece(self,fragments):
        while self.active:
            self.tick()
            if not self.active:break
            try:
                return fragments.get(timeout=POLL_S)
            except queue.Empty:
                pass
        return fragments.get()


class LiveCell(CarryCell):
    def __init__(self,*args):
        super().__init__(*args)
        if getattr(self.actor,'snapshot_wait',False):
            from .snapshot_wait import WaitingClock
            self.stream.idle_clock=WaitingClock(self)
        else:
            self.stream.idle_clock=IdleClock(self)

    def rpc(self,i,cid,trail,images,name,params,*,live=None):
        if self.channel.has_pending():
            return super().rpc(i,cid,trail,images,name,params,live=live)
        clock=self.stream.idle_clock
        clock.tick(final=True)
        result=super().rpc(i,cid,trail,images,name,params,live=live)
        clock.after(i,name,result)
        return result

    def infer(self,i,wire):
        if hasattr(self.stream.idle_clock,'before_request'):
            self.stream.idle_clock.before_request(i)
        result=super().infer(i,wire)
        # Continue across a sealed envelope when its RPC has yet to run.
        clock=self.stream.idle_clock
        if clock.active and not self.owner.isolated and not self.sim.locked and not self.terminal:
            if result.get('error'):
                self.abandon('inference_error')
            else:
                clock.tick()
        return result

    def accept(self,i,msg):
        if not msg.get('tool_calls'):
            self.stream.idle_clock.tick(final=True)
        return super().accept(i,msg)

    def abandon(self,why):
        clock=self.stream.idle_clock
        if clock.active:
            self.emit('idle_unfinished',**clock.active,reason=why)
            clock.active=None

    def close(self):
        self.abandon('session_close')
        super().close()
