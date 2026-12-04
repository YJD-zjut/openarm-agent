"""Bounded single-request protocol for external reader/observer integration.

Pure state machine: no CAN, ROS, driver changes or automatic retries.
READY authorizes one send; DONE requires successful send, independent reply,
and subsequent independent normal feedback. Times are host monotonic times.
"""
import math
import struct


class Handshake:
    def __init__(self, session_id, timeout=.1):
        if not session_id or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError('Invalid session or timeout')
        self.session_id, self.timeout = session_id, timeout
        self.pending = None
        self.used = set()
        self.results = []
        self.fault = None

    def fail(self, reason):
        self.fault = self.fault or reason
        raise RuntimeError(self.fault)

    def tick(self, now):
        if self.fault:
            raise RuntimeError(self.fault)
        if not math.isfinite(now):
            self.fail('invalid_time')
        if self.pending and now > self.pending['deadline']:
            self.fail('handshake_timeout')

    def prepare(self, session_id, request_id, joint, rid, now, before):
        self.tick(now)
        if session_id != self.session_id or not request_id or self.pending:
            self.fail('session_or_overlap')
        if joint not in range(1,8) or rid not in (80,81) or (joint,rid) in self.used:
            self.fail('invalid_or_repeated_field')
        if any(r['request_id']==request_id for r in self.results):
            self.fail('reused_request_id')
        if before['state'] != 1 or not 0 <= now-before['t'] <= self.timeout:
            self.fail('stale_or_disabled_before')
        self.used.add((joint,rid))
        self.pending = dict(request_id=request_id, joint=joint, rid=rid,
                            ready=now, deadline=now+self.timeout,
                            before=dict(before), sent=None, reply=None, after=None)
        return dict(kind='READY',session_id=self.session_id,request_id=request_id)

    def submitted(self, session_id, request_id, success, send_begin, send_end, now):
        self.tick(now)
        p=self.pending
        if not p or session_id!=self.session_id or request_id!=p['request_id'] or p['sent'] is not None:
            self.fail('unmatched_or_duplicate_send_record')
        if not success:
            self.fail('send_failed')
        if not all(math.isfinite(t) for t in (send_begin,send_end)) or not p['ready'] <= send_begin <= send_end <= now:
            self.fail('invalid_send_times')
        p['sent'] = dict(begin=send_begin,end=send_end,source='host_send_call')
        return self.complete()

    def reply(self, can_id, data, received, now):
        self.tick(now)
        p=self.pending
        if not p or len(data)!=8 or can_id!=16+p['joint'] or data[:4]!=bytes([p['joint'],0,0x33,p['rid']]):
            self.fail('unexpected_reply')
        if p['reply'] is not None or not p['ready'] <= received <= now:
            self.fail('duplicate_or_invalid_reply')
        value=struct.unpack('<f',data[4:])[0]
        if not math.isfinite(value):
            self.fail('nonfinite_reply')
        p['reply']=dict(t=received,value=value,raw=data.hex(),source='independent_receive')
        return self.complete()

    def feedback(self,joint,state,q_code,received,now):
        self.tick(now)
        p=self.pending
        if p and joint==p['joint'] and p['reply'] and received>p['reply']['t'] and p['after'] is None:
            if state!=1 or not p['reply']['t'] < received <= now:
                self.fail('invalid_after_feedback')
            p['after']=dict(t=received,state=state,q_code=q_code)
        return self.complete()

    def complete(self):
        p=self.pending
        if p and all(p[k] is not None for k in ('sent','reply','after')):
            if p['reply']['t'] < p['sent']['begin']:
                self.fail('reply_predates_send')
            self.results.append(dict(p))
            self.pending=None
            return dict(kind='DONE',session_id=self.session_id,request_id=p['request_id'])
        return None

    def echo(self,can_id,data,now):
        self.tick(now)
        # Echo never creates a second request or substitutes for a reply.
        requests=self.results+([self.pending] if self.pending else [])
        if can_id!=0x7ff or not any(data==bytes([p['joint'],0,0x33,p['rid'],0,0,0,0]) for p in requests):
            self.fail('unexpected_echo')
