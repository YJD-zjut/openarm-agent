"""Independent PROF1 timing and region audit; no new inference or simulator."""
import io
import json
import subprocess
import sys
import tarfile
from hashlib import sha256
import numpy as np
from scipy.ndimage import label
from rua_r06.reconcile import check


def review(repo):
    def read(name):
        return subprocess.check_output(['git','-C',repo,'show',
            'acf13241:research/r06_monitor/M06-PROF/PROF1/'+name])

    def manifest(name):
        rows=[s.split('  ',1) for s in read(name).decode().splitlines()]
        out={path:h for h,path in rows}
        check(len(out)==len(rows),'duplicate member')
        return out

    raw=manifest('run-originals.sha256')
    expected=manifest('professional-originals.sha256')
    files={}
    with tarfile.open(fileobj=io.BytesIO(read('professional-originals.tar.xz'))) as archive:
        for item in archive:
            check(item.isfile() and item.name not in files,'unexpected entry')
            files[item.name]=archive.extractfile(item).read()
    check({k:sha256(v).hexdigest() for k,v in files.items()}==expected,'originals')
    events=list(map(json.loads,read('events.jsonl').splitlines()))
    dispatch=json.loads(read('dispatch.json'))
    return analyze(files,events,dispatch,json.loads(read('result.json')),raw,expected)


def analyze(files,events,dispatch,report,raw,expected):
    start,end=dispatch['start_ns'],dispatch['end_ns']
    seqs={}
    active=None
    waiting=set()
    used=set()
    returned=[]
    replacements=0
    last=0
    for e in events:
        check(e['ns']>=last,'unordered')
        last=e['ns']
        k=e['kind']
        n=e.get('seq')
        if k=='queued':
            check(n not in seqs,'duplicate')
            seqs[n]=e
            waiting.add(n)
            for view in e['source']['views'].values() if raw is not None else ():
                check(view['evidence']=='sha256:'+raw['stream/'+view['file']],'stream manifest')
        elif k=='replaced':
            check(n in waiting and not seqs[n]['request'] and e['by'] not in seqs,'replacement')
            waiting.remove(n)
            replacements+=1
        elif k=='selected':
            check(active is None and n in waiting,'unbound or concurrent')
            waiting.remove(n)
            active=n
        elif k=='returned':
            check(active==n,'return')
            active=None
        elif k=='professional_return':
            rec=e['record']
            check(active==rec['seq'] and rec['source']==seqs[active]['source'] and
                  rec['request']==seqs[active]['request'],'changed active input')
            check(seqs[active]['ns']<=rec['start_ns']<=rec['end_ns']<=e['ns'],'worker times')
            used.add((active,rec['camera']))
            returned.append((rec,e['ns']))
        else:
            raise ValueError(k)
    check(not waiting and not active and len(used)==len(returned),'unfinished or duplicate')
    auto=[x['source'] for x in seqs.values() if not x['request']]
    manual=[x for x in seqs if seqs[x]['request']]
    check(all((n,'d415') in used for n in manual),'explicit read')
    rows=[]
    for rec,logged in returned:
        src=rec['source']
        cam=rec['camera']
        page=rec['result']
        check(expected[rec['input_file']]==rec['input_sha256'] and
              expected[rec['file']]==rec['output_sha256'],'source binding')
        with np.load(io.BytesIO(files[rec['input_file']]),allow_pickle=False) as x, \
             np.load(io.BytesIO(files[rec['file']]),allow_pickle=False) as y:
            ident=json.loads(str(x['identity']))
            check(ident['camera']==cam and json.loads(str(x['body']))==src['state'] and
                  all(page['source'][k]==v for k,v in ident.items()),'identity')
            p=y['probability']
            check(p.shape==x['z'].shape==x['rgb'].shape[:2] and
                  np.isfinite(p).all() and np.all((p>=0)&(p<=1)),'probability')
            original=y['labels']
            parts,count=label(p>=page['threshold'],np.ones((3,3)))
            check(count==page['total_components']==len(page['regions']) and
                  np.array_equal(parts>0,original>0),'components')
            for region in page['regions']:
                mask=original==region['label']
                idx=parts[mask]
                check(len(idx)==region['pixels'] and idx[0]>0 and np.array_equal(parts==idx[0],mask),'region')
        def later(ns):
            return next((v['step'] for v in auto if start<=ns<v['capture_ns']<=end),None)
        rows.append(dict(seq=rec['seq'],camera=cam,regions=count,
            dispatch_remaining_ms=(end-rec['end_ns'])/1e6,logged_remaining_ms=(end-logged)/1e6,
            later_after_worker=later(rec['end_ns']),later_after_log=later(logged)))
    check(report['dispatch']==dispatch and all(v['run']==report['run'] for v in auto),'run')
    check(len(rows)==len(report['rows']) and all(
        (a['seq'],a['camera'],a['later_after_worker'])==(b['seq'],b['camera'],b['later_revision'])
        for a,b in zip(rows,report['rows'])),'report comparison')
    return dict(auto=len(auto),manual=manual,replacements=replacements,rows=rows,
                scope='Manifest binding and derivative files only. No full simulation archive, causal use or action claim.')


if __name__=='__main__':
    print(json.dumps(review(sys.argv[1]),indent=2))
