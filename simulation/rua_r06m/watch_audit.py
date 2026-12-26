"""Offline query, image and timing audit. No import of the watch code or model."""
from pathlib import Path
import io,os,sys,base64,json,tarfile
from hashlib import sha256
from collections import Counter
import cv2
from PIL import Image
import numpy as np

out=Path(os.environ['R04_OUTPUT'])
portable=len(sys.argv)>1
base=Path(sys.argv[1]) if portable else out.parent
job=base/'M05-R06SWATCH3'
run=(job/'run').read_text()
def read(path):return json.loads(path.read_bytes())
def lines(path):return list(map(json.loads,path.read_bytes().splitlines()))
def digest(p):return sha256(p.read_bytes()).hexdigest()
root=(out if portable else Path('runs'))/run
if portable:
    manifest=read(base/'I01-R06SWAUD1'/'sha.json')
    with tarfile.open(base/'review.tar.xz','r|xz') as a:
        for item in a:
            assert item.isfile() and item.name in manifest and '..' not in Path(item.name).parts and not Path(item.name).is_absolute()
            raw=a.extractfile(item).read()
            assert sha256(raw).hexdigest()==manifest[item.name]
            p=root/item.name
            p.parent.mkdir(exist_ok=True,parents=True)
            with p.open('xb') as f:f.write(raw)
else:
    manifest={str(p.relative_to(root)):digest(p) for p in sorted(root.rglob('*')) if p.is_file()}
    (out/'sha.json').write_text(json.dumps(manifest,indent=2))

stream=lines(root/'stream.jsonl')
assert all(e['run']==run and e['revision']==i for i,e in enumerate(stream,1))
assert not read(job/'professional-release.json')['worker_same_birth_alive']
events=read(root/'events.json')
calls={r['i']:r['result'] for r in events['calls']}
assert events['termination']=='stop' and all(x['schema'] for x in events['calls'])
def request(n):return read(root/(str(n)+'.request.json'))['messages']
for turn,answer in calls.items():
    wire,=[m for m in request(turn+1) if m.get('tool_call_id')=='fix-'+str(turn)]
    assert json.loads(wire['content'])==answer
def pixel(turn):
    pic=request(turn)[-1]['content'][-1]
    return np.asarray(Image.open(io.BytesIO(base64.b64decode(pic['image_url']['url'].split(',')[1],validate=True))))
key=calls[1]['watch_id']
log=lines(root/(key+'.semantic.jsonl'))
final=[x['outcome'] for x in log if x['kind']=='returned']
assert final==read(job/'result.json')['final']['rows']
got=calls[5]['rows']+calls[12]['rows']
assert got==final[:len(got)] and len(got)==calls[12]['cursor']
assert len(log) and log[-1]['kind']=='end'
journal=lines(root/'local-semantic-regions/queries.jsonl')
records=read(job/'records.json')
assert len(set(r['request_id'] for r in records))==len(records)
action,=[x for x in lines(job/'tools.jsonl') if x['name']=='execute_grasp_attempt']
target=calls[10]['query_id']
assert calls[9]['query_id']==target and target in [r['query_id'] for r in got]
chosen=next(v for v in got if v['query_id']==target)
assert calls[10]['recency']['historical'] and calls[10]['capture_relative']['state_id']==chosen['state_id']
counts=Counter(x['kind'] for x in log)
rows=[]
for item,entry,record in zip(final,journal,records,strict=True):
    q=item['query_id']
    meta=read(root/'local-semantic-regions'/(q+'.json'))
    b=entry['backend']
    assert meta['backend']==b and entry['query_id']==q and b['client_request_id']==record['request_id'] and record['delivered']
    assert item['archive']==meta['archive']
    e=stream[item['archive']['revision']-1]
    assert e['state_id']==item['state_id']==b['source']['snapshot_id'] and e['camera']==item['archive']['camera']=='d415'
    assert e['published_ns']==item['published_ns'] and e['captured_ns']==item['capture_ns']
    assert e['published_ns']<=entry['start_ns']<=record['start_ns']<=record['end_ns']<=entry['end_ns']<=item['available_ns']
    saved=root/'stream'/e['file']
    if not portable or q==target:
        assert 'sha256:'+digest(saved)==e['evidence']
        with np.load(saved,allow_pickle=False) as src:rgb=src['rgb']
        assert sha256(cv2.imencode('.png',rgb[:,:,::-1])[1].tobytes()).hexdigest()==b['image_sha256']
        raw=root/'local-semantic-regions'/(q+'.npz')
        assert digest(raw)==meta['probability_sha256']
        if q==target:
            assert calls[11]['frames'][0]['revision']==e['revision'] and np.array_equal(pixel(12),rgb)
            with np.load(raw,allow_pickle=False) as ar:
                _,labels=cv2.connectedComponents((ar['probability']>=meta['threshold']).astype('uint8'),connectivity=8)
            rid=calls[10]['region_id']
            assert rid.startswith(q+':') and np.array_equal(pixel(11),255*(labels==int(rid.split(':')[-1])))
    later=[v for v in stream if v['captured_ns']>item['available_ns'] and v['captured_ns']<action['end']]
    travel=max((np.linalg.norm(np.subtract(v['tcp_m'],e['tcp_m'])) for v in later),default=None)
    rows.append(dict(query=q,revision=e['revision'],remaining_samples=len(later),later_max_displacement_m=travel,
        captured_and_available_inside=action['start']<e['captured_ns']<item['available_ns']<action['end'],
        first_read=q in [r['query_id'] for r in calls[5]['rows']],lag_s=(item['available_ns']-e['captured_ns'])/1e9))
assert calls[12]['stopping'] and calls[7]['stopping']
summary=dict(run=run,selected=target,frames=len(stream),counts=dict(counts),delivered=len(got),
             completed_inside=sum(v['captured_and_available_inside'] for v in rows),
             inside_before_later_capture=sum(v['captured_and_available_inside'] and v['remaining_samples']>0 for v in rows),
             action_s=(action['end']-action['start'])/1e9,rows=rows)
print({k:v for k,v in summary.items() if k!='rows'},flush=True)
(out/'result.json').write_text(json.dumps(summary,allow_nan=False))
if not portable:
    with tarfile.open(out/'review.tar.xz','x:xz',preset=2) as a:
        for name in manifest:
            p=Path(name)
            if len(p.parts)==1:
                if p.suffix not in ('.json','.jsonl','.npz'):continue
            elif p.parts[0]=='local-semantic-regions':
                if p.suffix=='.npz' and p.name!=target+'.npz':continue
            elif name!='stream/'+stream[chosen['archive']['revision']-1]['file']:continue
            a.add(root/name,arcname=name,recursive=False)
