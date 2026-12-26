"""Opt-in query reconnection for a still-active, acknowledged inference.

No inference replay, historical unknown recovery, remote cancellation or action
permission. Bad identity, malformed content and terminal errors use BoundService's
existing unknown path. Only transport errors reading the SAME request reconnect.
"""
from http.client import IncompleteRead
import json
import os
from threading import Event, Lock
import time

from rua_r05m.client import MonitoredService
from rua_r05m.session_binding import BoundService, check_identity


class ReadStopped(ConnectionError):
    pass


class PersistentRead(BoundService):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.read_identity=None
        self.stop_read=Event()
        self.record_lock=Lock()

    def record_read(self,event,**fields):
        row=dict(event=event,wall_ns=time.time_ns(),monotonic_ns=time.monotonic_ns(),
                 identity=self.read_identity,**fields)
        with self.record_lock, (self.out/'query-transport.jsonl').open('a') as dest:
            print(json.dumps(row,allow_nan=False),file=dest,flush=True)
            os.fsync(dest.fileno())

    def request_stop(self):
        """Stop local delivery. Does not claim the remote inference is stopped."""
        self.stop_read.set()

    def once(self,method,path,value=None):
        if (method,path)==('POST','/submit'):
            # Single submit. A lost acknowledgment remains unknown forever.
            result=MonitoredService.once(self,method,path,value)
            code,ack=result
            if code==202 and ack.get('accepted') is True:
                identity=ack['identity']
                check_identity(identity,value['client_request_id'],self.run_id,self.endpoint)
                self.read_identity=dict(identity)
            return result
        if not (method=='GET' and self.read_identity is not None and
                path=='/requests/'+self.read_identity['request_id']):
            return MonitoredService.once(self,method,path,value)
        identity=dict(self.read_identity)
        errors=0
        while True:
            if self.stop_read.is_set():
                self.record_read('reader_stopped',remote_terminal='unknown')
                raise ReadStopped('local reader stopped, remote state unknown')
            try:
                result=MonitoredService.once(self,method,path,value)
            except (OSError,IncompleteRead) as exc:
                errors+=1
                self.record_read('query_transport_error',error=type(exc).__name__,occurrence=errors,
                                 action='query same acknowledged ID only')
                self.stop_read.wait(.2)
                continue
            if self.stop_read.is_set():
                self.record_read('reader_stopped',remote_terminal='unknown',response_ignored=True)
                raise ReadStopped('local reader stopped before delivery')
            if self.read_identity!=identity:
                raise ValueError('reader identity changed')
            if errors:self.record_read('query_reconnected',errors=errors)
            return result

    def request(self,method,path,value=None):
        try:
            return super().request(method,path,value)
        finally:
            if (method,path)==('POST','/infer'):
                self.read_identity=None
