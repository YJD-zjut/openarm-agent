"""Independent raw packet reprojection. No model, simulator, or object truth."""
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from jsonschema import Draft202012Validator
import os, json, sys, io, tarfile
import numpy as np
from .local_regions import LocalRegions
from .cross_view import CrossView

out=Path(os.environ['R04_OUTPUT'])
job=out.parent/'M05-R06PROF3'
archive=out.parent/'M01-R06CROSS2'
portable=len(sys.argv)==2
if portable:
    run=Path(sys.argv[1])
    archive=run/archive.name
    job=run.parent/'M06-PROF'/job.name
    package=job/'originals.tar.xz'
    assert sha256(package.read_bytes()).hexdigest()==(job/'originals.sha256').read_text().split()[0]
    with tarfile.open(package,'r|xz') as tar:
        packets={m.name:tar.extractfile(m).read() for m in tar if m.isfile() and m.name.endswith('.npz')}
rows=json.loads((job/'result.json').read_bytes())['rows']
payload=json.loads((archive/'result.json').read_bytes())
if not portable:run=Path('runs')/payload['run']
log=list(map(json.loads,(run/'stream.jsonl').read_bytes().splitlines()))
old=LocalRegions(semantic_port=19156)
new=CrossView(semantic_port=19156)
sizes=[]
for n in (0,1,7):
    sim=SimpleNamespace(ops=[None]*n)
    def tools(d):
        t=d.tools_for(sim,d.setup()[1])
        assert t==d.tools_for(sim,t)
        names={x['function']['name']:x for x in t}
        assert len(names)==len(t)
        return names
    base=tools(old)
    now=tools(new)
    sizes.append([n,len(base),len(now)])
    spec=now.pop('project_region_to_view')['function']
    assert now==base
    schema=spec['parameters']
    Draft202012Validator.check_schema(schema)
    valid=Draft202012Validator(schema).is_valid
    for address in (dict(source_kind='snapshot',snapshot_id='id'),
                    dict(source_kind='recorded_view',reference='ref',revision=1)):
        x=dict(address,camera='d415',query_id='id',region_id='x')
        assert valid(x) and not valid(dict(x,reference='ref',snapshot_id='id'))
        assert not valid({k:v for k,v in x.items() if k not in ('snapshot_id','revision')})

def raw(e):
    assert e['run']==payload['run']
    if portable and e['revision']!=2:
        row,=[r for r in rows if r['source']['state']['state_id']==e['state_id'] and r['camera']==e['camera']]
        raw_bytes=packets[row['input_file']]
        assert sha256(raw_bytes).hexdigest()==row['input_sha256']
    else:
        raw_bytes=((run if portable else run/'stream')/e['file']).read_bytes()
        assert e['evidence']=='sha256:'+sha256(raw_bytes).hexdigest()
    with np.load(io.BytesIO(raw_bytes),allow_pickle=False) as f:
        return tuple(f[k].astype(float) for k in ('K','T','z'))

checked=[]
for result in payload['records']:
    c=result['coverage']
    s=c['source']
    row,=[r for r in rows if r['camera']==s['camera'] and r['source']['state']['state_id']==s['state_id']]
    f=job/row['file']
    content=packets[row['file']] if portable else f.read_bytes()
    assert sha256(content).hexdigest()==row['output_sha256']
    with np.load(io.BytesIO(content),allow_pickle=False) as a:
        mask=a['labels']==int(c['region_id'].split(':')[-1])
    e1,e2=[next(e for e in log if e['state_id']==s['state_id'] and e['camera']==c[k]['camera'])
           for k in ('source','destination')]
    k,t,z=raw(e1)
    K,T,Z=raw(e2)
    y,x=np.where(mask & np.isfinite(z) & (z>0))
    rays=np.linalg.solve(k,np.vstack((x,y,np.ones_like(x))))
    local=np.linalg.solve(T,t)@np.vstack((rays*z[y,x],np.ones_like(x)))
    front=local[2]>0
    projected=K@local[:3,front]
    uv=np.floor(projected[:2]/projected[2]+.5).astype(int)
    inside=np.all((uv>=0)&(uv<np.array(Z.shape[::-1])[:,None]),axis=0)
    u,v=uv[:,inside]
    nearest=np.full(Z.shape,np.inf)
    np.minimum.at(nearest,(v,u),projected[2,inside])
    used=np.isfinite(nearest)
    ok=used & np.isfinite(Z) & (Z>0)
    assert [int(i) for i in (mask.sum(),len(x),(~front).sum(),(~inside).sum(),inside.sum(),used.sum(),ok.sum())]==[
        c[k] for k in ('source_pixels','valid_source','behind','outside','inside','unique_destination_pixels','valid_destination')]
    assert c['box_xyxy_exclusive']==([min(u),min(v),max(u)+1,max(v)+1] if len(u) else None)
    q=c['depth_minus_nearest_projected_m_p10_p50_p90']
    if ok.any():np.testing.assert_allclose(q,np.quantile(Z[ok]-nearest[ok],[.1,.5,.9]),atol=1e-10,rtol=0)
    else:assert q is None
    checked.append(c['region_id'])
assert len(set(checked))==len(checked)==sum(len(r['result']['regions']) for r in rows)
result=dict(portable=portable,verified=len(checked),tools=sizes,coverage_sha256=sha256((archive/'result.json').read_bytes()).hexdigest())
print(result)
(out/'result.json').write_text(json.dumps(result,indent=2))
