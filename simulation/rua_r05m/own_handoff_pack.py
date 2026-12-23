"""Pack exact existing A11/A12 originals for peer review without rerunning episodes."""
import hashlib,json,os,tarfile
from pathlib import Path

def main(simulation,jobs):
    sim=Path(simulation);jobs=Path(jobs);out=Path(os.environ['R04_OUTPUT']);manifest={}
    for tag,uid,first in [('A11','db890ead29d043d39b238522ed96da39',1),('A12','cd903491c1554c29b84e973c5f5db364',0)]:
        root=sim/'runs'/uid;events=json.loads((root/'events.json').read_text());assert events['termination']=='stop'
        requests=sorted(root.glob('*.request.json'),key=lambda f:int(f.name.split('.')[0]));last=int(requests[-1].name.split('.')[0]);selected=[root/f'{i}.{ext}.json' for i in sorted({first,last}) for ext in ['request','response']]
        selected += [root/n for n in ['events.json','operations.json','camera_model.json']]
        selected += [root/(name+'.'+suffix) for name in [] for suffix in []]
        for body in root.glob('*.body.json'):
            row=json.loads(body.read_text())['measurement']
            if 1<=row['time_s']<=5:
                sid=body.name.split('.')[0];selected.append(body)
                for cam in ['d415','d435']:selected.append(root/(sid+cam+'.png'))
        for n in ['effect.json','original-evaluation.json']:
            selected.append(jobs/('M05-POST'+tag[1:])/n)
        selected.append(jobs/('M05-AUDIT'+tag[1:])/'audit.json')
        for n in ['request','start','exit']:selected.append(jobs/('M05-'+tag)/n)
        archive=out/(tag+'-originals.tar.xz');files={}
        with tarfile.open(archive,'w:xz') as t:
            for p in selected:
                name=(uid+'/'+str(p.relative_to(root))) if p.is_relative_to(root) else 'jobs/'+p.parent.name+'/'+p.name
                assert name not in files;files[name]=hashlib.sha256(p.read_bytes()).hexdigest();t.add(p,arcname=name,recursive=False)
        with tarfile.open(archive) as t:
            assert all(hashlib.sha256(t.extractfile(n).read()).hexdigest()==h for n,h in files.items())
        manifest[tag]=dict(archive=archive.name,sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),bytes=archive.stat().st_size,files=files,scope='Exact first window query+receipt, final input/output, raw interval images, events/call index, original operation receipts and postdecision-excluded physics summary. Not full high-frequency original run.')
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2));print('two exact review bundles verified',sum(len(v['files']) for v in manifest.values()))

if __name__=='__main__':
    import sys
    main(*sys.argv[1:])
