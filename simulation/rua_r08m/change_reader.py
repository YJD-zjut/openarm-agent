"""Evaluation candidate: optional reader of already taken OpenArm exposures.

No added frame, blocked motion, hand-off of the simulation, or automatic action.
Original actor requests, state checks and unknown isolation remain in the writer.
"""
from concurrent.futures import ThreadPoolExecutor
from time import monotonic_ns

from backend import put
from .visible_change import bundle, header, compare, compact
from .observed_motion import Predicted
from .support import ContactClock
from .episode import main


def applicable(record, op, result, run):
    """Scope a *past measurement* to its receipt, not to the current world."""
    a,b = record['source'],record['dest']
    return (a['run'] == b['run'] == run and
            op.get('tool') == 'execute_grasp_attempt' and
            op.get('attempt_id') == result.get('attempt_id') and
            op.get('status') == result.get('status') == 'completed' and
            not (op.get('halted') or result.get('halted') or result.get('execution_unknown')) and
            op.get('observation_before') == a['sid'] and
            op.get('alignment',{}).get('snapshot_id') == b['sid'] and
            op['operation_number'] == result.get('operation_number') == b['op'] == a['op']+1 and
            op['actual_before']['sim_time'] == a['sim_s'] <= b['sim_s'] <= op['actual_after']['sim_time'])


class ReaderBody(ContactClock):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.reader = None
        self.read_trace = []
        self.last_external = None

    def get_robot_snapshot(self):
        packet = super().get_robot_snapshot()
        if self.reader is not None:
            try:
                self.reader(self)
            except Exception as err:
                self.read_trace.append(dict(scope='internal', unavailable=type(err).__name__))
        return packet

    def move(self, q, f, label):
        if self.reader is not None:
            self.read_trace.append(dict(scope='native_stage',label=label,
                ns=monotonic_ns(),sim_s=float(self.d.time)))
        return super().move(q,f,label)

    def close(self):
        super().close()
        # The driver, never a worker, writes the trace after native physics.
        put(self.run / 'read_pairs.json', self.read_trace)


class Reader(Predicted):
    sim_class = ReaderBody
    mode = 'overlap'

    def _external(self,sim,result):
        before = sim.last_external
        sim.last_external = None
        begin = monotonic_ns()
        row = dict(scope='requested',start_ns=begin)
        sim.read_trace.append(row)
        try:
            sim.current(result['snapshot_id'])
            current = bundle(sim)
            h = header(current)
            if result['snapshot_id'] != h['sid'] or result['operation_number'] != h['op']:
                raise ValueError('source_binding')
            if any(len(result['surfaces'][f.camera]) != len(f.regions) for f in current):
                raise ValueError('unpublished_region')
            row.update(current=h, pinned_ns=monotonic_ns())
            sim.last_external = current
            if before is not None:
                if before[0].ts == current[0].ts:
                    row['same_clock'] = True
                    return result
                data = compare(before, current)
                row.update(data=data, attached_ns=monotonic_ns())
                return dict(result, prior_surface_evidence=compact(data))
        except Exception as e:
            row.update(unavailable=type(e).__name__)
        return result

    def call(self,sim,name,args,events):
        if name != 'execute_grasp_attempt' or sim.last_external is None:
            result = super().call(sim,name,args,events)
            if name == 'get_robot_snapshot' and isinstance(result,dict):
                return self._external(sim,result)
            return result
        source = sim.last_external
        row = dict(scope='alignment',mode=self.mode, offered_ns=monotonic_ns())
        sim.read_trace.append(row)
        work = {}
        def tap(s):
            if work or not s.ops or s.ops[-1].get('status')!='started':
                raise ValueError('no_unique_active_owner')
            op = s.ops[-1]
            if op.get('tool')!=name or op['observation_before']!=source[0].sid:
                raise ValueError('missing_origin')
            row.update(attempt=op['attempt_id'],heard_ns=monotonic_ns())
            dest = bundle(s)
            work['dest'] = dest
            row.update(pinned_ns=monotonic_ns())
            if self.mode=='overlap':
                pool = work['pool'] = ThreadPoolExecutor(max_workers=1)
                work['job'] = pool.submit(compare,source,dest)
            elif self.mode!='serial':
                raise ValueError('mode')
        sim.reader = tap
        try:
            result = super().call(sim,name,args,events)
        finally:
            sim.reader = None
            row.update(writer_return_ns=monotonic_ns(), at_return_s=float(sim.d.time))
            if 'pool' in work:
                work['pool'].shutdown(wait=False)
        if not work or row.get('unavailable'):
            return result
        try:
            if self.mode=='serial':
                data = compare(source,work['dest'])
            elif not work['job'].done():
                row['late'] = True
                return result
            else:
                data = work['job'].result()
                if data['ready_ns'] > row['writer_return_ns']:
                    row.update(late=True,data=data)
                    return result
            row.update(data=data)
            if not (sim.ops and not sim.locked and
                    row['attempt']==sim.ops[-1]['attempt_id'] and
                    applicable(data,sim.ops[-1],result,sim.run.name)):
                row['unmatched_or_unconfirmed'] = True
                return result
            field = dict(compact(data), at='during this approach, BEFORE descent/closure. Historical only.')
            row['attached_ns'] = monotonic_ns()
            return dict(result, prior_to_closure_evidence=field)
        except Exception as exc:
            row['unavailable']=type(exc).__name__
            return result


class AfterReturn(Reader):
    mode = 'serial'


if __name__ == '__main__':
    main(Reader)
