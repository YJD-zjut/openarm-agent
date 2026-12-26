"""Monitor CLIP2/PROF3, offline evidence only."""
import base64
from hashlib import sha256
import io
import json
import subprocess
import sys
import tarfile
import numpy as np
from rua_r06.review_prof1 import analyze,check


def load(repo,tag):
    def read(name):
        return subprocess.check_output(['git','-C',repo,'show',
            f'be92a854:research/r06_monitor/M06-PROF/{tag}/{name}'])
    archive=read('originals.tar.xz')
    check(sha256(archive).hexdigest()==read('originals.sha256').split()[0].decode(),'digest')
    files={}
    with tarfile.open(fileobj=io.BytesIO(archive)) as t:
        for m in t:
            check(m.isfile() and m.name not in files,'member')
            files[m.name]=t.extractfile(m).read()
    return files,json.loads(read('result.json'))


def review(repo):
    data,_=load(repo,'M03-R06CLIP2')
    paired={}
    times={}
    for name in ('cpu','cuda'):
        times[name]=[]
        paired[name]=[]
        for ix,e in enumerate(json.loads(data[name+'-client.json']),1):
            rid=e['request_id']
            key=name+'-service/'+rid
            wire,resp,identity=[json.loads(data[key+'.'+s+'.json']) for s in ('wire','response','identity')]
            check(e['delivered'] and identity==e['identity'] and identity['request_id']==rid
                  and wire['client_request_id']==resp['client_request_id']==rid
                  and e['forward_index']==resp['forward_index']==ix,'identity')
            check(sha256(base64.b64decode(wire['image_base64'])).hexdigest()==wire['image_sha256']
                  ==resp['image_sha256'],'image')
            with np.load(io.BytesIO(base64.b64decode(resp['probability_npz_base64'])),allow_pickle=False) as arr:
                p=arr['probability']
                check(np.isfinite(p).all() and sha256(p.tobytes()).hexdigest()==resp['probability_array_sha256'],'array')
            times[name].append((e['end_ns']-e['start_ns'])/1e9)
            paired[name].append(([resp[k] for k in ('description','image_sha256','weights_sha256','input_tensor_sha256')],p))
    check(len(paired['cpu'])==len(paired['cuda'])==13,'count')
    diff=[]
    for (k,p),(j,q) in zip(paired['cpu'],paired['cuda']):
        check(k==j and p.shape==q.shape,'pair')
        diff.append([float(np.max(np.abs(p-q))),int(np.count_nonzero((p>=.5)!=(q>=.5)))])
    files,report=load(repo,'M05-R06PROF3')
    events=list(map(json.loads,files['events.jsonl'].splitlines()))
    audit=analyze(files,events,report['dispatch'],report,None,{k:sha256(v).hexdigest() for k,v in files.items()})
    return dict(medians_first12={k:float(np.median(v[:12])) for k,v in times.items()},differences=diff,
                audit=audit,scope='Dispatch boundaries from report. No raw stream comparison, physics or autonomy claim.')


if __name__=='__main__':
    print(json.dumps(review(sys.argv[1]),indent=2))
