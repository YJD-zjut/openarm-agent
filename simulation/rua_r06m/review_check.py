"""Offline original image packet and synthetic delayed/failed transport checks."""
from pathlib import Path
import os,json,time
from threading import Event
from rua_r06m.review import Review

out=Path(os.environ['R04_OUTPUT'])
data=json.loads((out.parent/'M01-R06PAIR1/parallel.json').read_bytes())
run=Path('runs')/data['run']
rows=data['rows'][2:4]
checks={}
for mode in ('ok','late','unknown','tool','error'):
    entered=Event()
    release=Event()
    calls=[]
    def client(wire):
        calls.append(wire)
        entered.set()
        release.wait()
        if mode=='unknown':
            raise ConnectionError()
        return dict(delivery='reply_received',error='failed' if mode=='error' else None,
            choices=[dict(finish_reason='stop',message=dict(content='synthetic',
                tool_calls=[dict(id='blocked')] if mode=='tool' else []))])
    review=Review(client,out/mode)
    try:
        review.submit(run,rows,'描述两幅图中可见的夹爪和物体关系。')
        assert entered.wait(10)
        assert review.poll() is None
        try:review.submit(run,rows,'duplicate')
        except ValueError:pass
        else:raise AssertionError('repeat')
        if mode=='late':boundary=time.monotonic_ns()
    finally:
        release.set()
        result=review.close()
    assert len(calls)==1 and not calls[0]['tools']
    assert ('text' in result)==(mode in ('ok','late'))
    if mode=='late':assert result['ready_ns']>boundary
    if mode=='unknown':assert result['status']=='delivery_unknown'
    checks[mode]=result
(out/'checks.json').write_text(json.dumps(checks,indent=2))
print({k:v['status'] for k,v in checks.items()})
