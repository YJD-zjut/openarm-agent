"""Developer controlled read queue, no network inference."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import patch

from r03re_probe import Continuous, pins, config
from r03re_window import SENSOR
from rua_r05.duplex import DuplexSession
from rua_r05.signal_history import check


class Body(Continuous):
    worker_flags = (SENSOR,)


def intercept(folder, wire, info, *args, **kwargs):
    (folder/'intercept.json').write_text(json.dumps(info))
    raise RuntimeError('D096 intentional offline intercept')


def main():
    pins()
    with Path('runs/g-attempt-R05D096').open('x') as f:
        f.write('controlled reader delay, no generation\n')
    b = Body(config('R04G', paced=True))
    print(b.run, flush=True)
    try:
        s = DuplexSession(b,'conditional')
        s.source = 'deterministic'
        release = Event()
        with patch('rua_r05.duplex.request',intercept):
            try:
                s.review_jobs = {}
                s.review_pool = ThreadPoolExecutor(max_workers=1)
                s.review_pool.submit(release.wait)
                for name, steps in [('first',2), ('second',5)]:
                    s.actor('ask'+name,'schedule_review',dict(question='Describe the view.'))
                    r=s.actor(name,'maintain_pose',dict(reference='current_state',steps=steps))
                    check(r['status']=='motion_completed' and not s.unknown and
                          not s.current()['locked'], 'hold failed')
                release.set()
                reports = [job.result() for job in s.review_jobs.values()]
                first, second = [b.run/'reviews'/key/'intercept.json' for key in s.review_jobs]
                check(reports[0]['status']=='no_new_capture' and not first.exists(),'cross-window')
                check(json.loads(second.read_bytes())['source']['step']==15,'source')
                print(reports)
            finally:
                release.set()
                s.close()
    finally:
        b.close()


if __name__=='__main__':
    main()
