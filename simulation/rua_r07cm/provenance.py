"""Optional bookkeeping before HistoryGallery and Latest.

Capture task, task that requested an overview, and current dispatch authority
are distinct. No extra image reads, captions, instructions or actor calls.
"""
from copy import deepcopy


def coalesced(window, run):
    """Identify same-window exposures omitted from the automatic projection.

    The last read may happen after the call returned (e.g. serial mode).
    Match capture *within* the recorded call, not reader time or result time.
    Never fill an unobserved capture by looking up a step number alone.
    """
    if not window.get('execution') or not run:
        return []
    start,end = window.get('start'),window.get('end')
    begin,stop = window.get('started_ns'),window.get('returned_ns')
    seen,records = window.get('seen'),window.get('capture_records')
    if (not isinstance(records,list) or not isinstance(seen,list)
            or any(type(n) is not int for n in (start,end,begin,stop,*seen))
            or not (0<=start<end and 0<begin<stop) or seen!=sorted(set(seen))):
        return []
    keep = {}
    for row in records:
        if not isinstance(row,dict) or row.get('run')!=run:
            continue
        step,stamp,receipt = (row.get(k) for k in ('step','capture_ns','received_ns'))
        digest = row.get('evidence')
        if (any(type(n) is not int for n in (step,stamp,receipt)) or step not in seen
                or not start<step<=end or not begin<=stamp<stop or stamp>receipt
                or not isinstance(digest,str) or not digest.startswith('sha256:')):
            continue
        keep[step] = row if step not in keep else None
    for row in window.get('stages',()):
        if isinstance(row,dict):
            keep.pop(row.get('step'),None)
    return [r for r in keep.values() if r is not None]


class SensorProvenance:
    """Opt in by mixing this before the existing gallery. No writes to the body."""
    record_motion_sources = True

    def actor(self,cid,name,args):
        if name!='sensor_history' or not isinstance(args,dict):
            return super().actor(cid,name,args)
        self._raw_request = cid,deepcopy(args)
        try:
            return super().actor(cid,name,args)
        finally:
            self._raw_request = None

    def event(self,kind,**data):
        if kind=='sensor_request':
            request = getattr(self,'_raw_request',None)
            if request and request[0]==data.get('call_id'):
                data['requested_args'] = request[1]
        result = super().event(kind,**data)
        if kind=='latest_window' and data.get('capture_records'):
            # Reuse the original gallery's exact file identity and conflict
            # handling. The event itself still distinguishes queued vs rendered.
            extra = coalesced(data,self.arm.run.name)
            if extra:
                self._record_owners(dict(data,stages=extra))
        return result
