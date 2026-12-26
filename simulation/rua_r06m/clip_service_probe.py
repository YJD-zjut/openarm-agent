"""Paired existing professional model residency diagnostic, no robot or policy."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

from .clip_local_service import ClipClient,once

def birth(pid):
    path=Path('/proc')/str(pid)
    if not path.exists():return None
    return dict(pid=pid,starttime=path.joinpath('stat').read_text().split(') ',1)[1].split()[19],
                cgroup=path.joinpath('cgroup').read_text())

def main():
    output=Path(os.environ['R04_OUTPUT'])
    corpus=Path.home()/'evorua-sim-runtime/R05M-sources/REGION1-full/outputs'
    original=json.loads((corpus/'result.json').read_bytes())
    report=dict(scope='Local existing CLIPSeg professional residency. No Agent, physics, school, training or production.',
                source=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),backends=[])
    for device,port in [('cpu',19308),('cuda',19309)]:
        service=output/(device+'-service')
        backend=dict(device=device,requests=[],source_images=[],completed=False)
        report['backends'].append(backend)
        # Port ownership is checked before creating a dedicated child.
        import socket
        with socket.socket() as check:check.bind(('127.0.0.1',port))
        log=(output/(device+'.log')).open('xb')
        begin=time.monotonic_ns()
        child=subprocess.Popen([str(Path.home()/'rua-perception/env/bin/python'),'-m',
             'rua_r06m.clip_local_service','--port',str(port),'--output',str(service),
             '--service',Path(os.environ['R04_OUTPUT']).name+'-'+device,'--device',device],stdout=log,stderr=subprocess.STDOUT)
        backend['bridge_birth']=birth(child.pid)
        client=None
        try:
            while True:
                if child.poll() is not None:raise RuntimeError('professional service exited during cold startup')
                try:
                    status,health=once(port,'GET','/')
                    if status==200 and health['alive']:break
                except (OSError,ValueError):pass
                time.sleep(.1)
            backend.update(cold_ready_s=(time.monotonic_ns()-begin)/1e9,
                           worker_birth=birth(health['worker']['worker_pid']),health=health)
            client=ClipClient(port,health['deployment'],Path(os.environ['R04_OUTPUT']).name+'-'+device)
            rows=original['source']+[original['source'][0]]
            for index,row in enumerate(rows):
                image=corpus/(str(row['revision'])+'-'+row['camera']+'.png')
                raw=image.read_bytes()
                probability,metadata=client.query(raw,row['query'],row['selected_source'])
                with np.load(corpus/row['output'],allow_pickle=False) as stored:old=stored['probability']
                record=client.records[-1]
                if metadata['forward_index']!=index+1:raise ValueError('forward not independently executed')
                measured=dict(index=index,revision=row['revision'],camera=row['camera'],description=row['query'],
                   image_sha256=hashlib.sha256(raw).hexdigest(),request_id=record['request_id'],
                   total_s=(record['end_ns']-record['start_ns'])/1e9,
                   original_total_s=row['elapsed_s'],original_inference_s=row['result']['backend']['inference_s'],
                   probability_exact=bool(np.array_equal(probability,old)),
                   probability_max_abs=float(np.max(np.abs(probability-old))),
                   threshold_xor_pixels=int(np.count_nonzero((probability>=.5)!=(old>=.5))),
                   metadata=metadata)
                if device=='cpu' and not measured['probability_exact']:
                    raise ValueError('resident CPU differs from frozen original probability')
                backend['requests'].append(measured)
                (output/'result.json').write_text(json.dumps(report,indent=2))
            # Duplicate submission must never produce another professional forward.
            last=client.records[-1]
            code,value=once(port,'POST','/submit',dict(client_request_id=last['request_id'],messages=[],tools=[]))
            assert code==409 and value['error']=='duplicate_request'
            wrong=dict(last['identity'],worker_pid=last['identity']['worker_pid']+1)
            code,value=once(port,'POST','/cancel',dict(request_id=last['request_id'],identity=wrong))
            assert code==409 and value['error']=='cancel_identity_mismatch'
            status,end=once(port,'GET','/')
            assert status==200 and end['alive'] and end['deployment']==health['deployment']
            backend.update(completed=True,duplicate_rejected=True,foreign_cancel_rejected=True,
                           final_health=end)
        finally:
            if client is not None:
                (output/(device+'-client.json')).write_text(json.dumps(client.records,indent=2))
            child.terminate()
            try:code=child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill();code=child.wait()
            log.close()
            backend['bridge_exit']=code
            for key in ('bridge_birth','worker_birth'):
                if key in backend:
                    current=birth(backend[key]['pid'])
                    backend[key.replace('birth','released')]=current is None or current!=backend[key]
            (output/'result.json').write_text(json.dumps(report,indent=2))
    assert all(b['completed'] and b['bridge_released'] and b['worker_released'] for b in report['backends'])
    print(json.dumps(dict(backends=[dict(device=b['device'],requests=len(b['requests']),
              median_total_s=float(np.median([r['total_s'] for r in b['requests']])),
              median_forward_s=float(np.median([r['metadata']['inference_s'] for r in b['requests']])),
              exact=sum(r['probability_exact'] for r in b['requests']),
              max_xor=max(r['threshold_xor_pixels'] for r in b['requests'])) for b in report['backends']])))

if __name__=='__main__':main()
