"""Optional read-only consumer for completed observations during blocking tools.

No simulator, command, goal, predictor or evaluator reference is passed to sink.
"""
from copy import deepcopy
from time import monotonic_ns
from threading import Thread
from .local_regions import LocalRegions
from .body_view import local_surface


def unpack(feed, reference, camera, description, row):
    a=row['archive']
    if (a['source_kind']!='recorded_view' or a['reference']!=reference or
            a['camera']!=camera or feed.reference!=reference):
        raise ValueError('foreign source')
    # Published feed entries are append-only. _load rechecks RGB-D and result hashes.
    result=LocalRegions._load(feed,row['query_id'])
    if (result.archive!=a or result.obs.identity.state_id!=row['state_id'] or
            result.obs.identity.time_s!=row['capture_sim_s'] or
            result.description!=description or result.count!=row['components']):
        raise ValueError('subscription binding')
    source=feed.log[a['revision']-1]
    if (source['captured_ns'],source['published_ns'])!=(row['capture_ns'],row['published_ns']):
        raise ValueError('publication clock')
    regions=result.page()['regions']
    for region in regions:
        region['capture_relative']=None
        if region['valid_depth_pixels']:
            try:region['capture_relative']=local_surface(result,region['region_id'])
            except ValueError as exc:region['geometry_error']=str(exc)[:160]
    return dict(run=feed.run.name,source=deepcopy(row),regions=regions,
                description=description,action_authorization=None,
                current_state=None,scope='Visible surfaces at capture only. Not object identities.')


class Consumer:
    def __init__(self,reader,sink):
        self.reader=reader
        self.sink=sink
        self.error=None
        self.cursor=0
        self.thread=Thread(target=self.loop,name='capture-read-'+reader.key)
        self.thread.start()

    def loop(self):
        r=self.reader
        try:
            while True:
                # Wait only in this consumer, never in the body or the predictor.
                with r.changed:
                    r.changed.wait_for(lambda:r.ended or len(r.rows)>self.cursor)
                    if self.cursor==len(r.rows):
                        if r.error:raise RuntimeError(r.error)
                        return
                    item=r.rows[self.cursor]
                start=monotonic_ns()
                data=unpack(r.feed,r.reference,r.camera,r.description,item)
                data.update(watch_id=r.key,cursor=self.cursor+1,read_ns=start,prepared_ns=monotonic_ns())
                self.sink(data)
                self.cursor+=1
        except Exception as exc:
            self.error=dict(kind=type(exc).__name__,detail=str(exc)[:240],after=self.cursor)
