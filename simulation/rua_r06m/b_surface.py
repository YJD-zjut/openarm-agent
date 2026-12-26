"""R06-B03 offline test. Appearance never authorizes an action."""
import base64,io,json,time
from hashlib import sha256
from pathlib import Path
import numpy as np
from rua_r04b.anchor import tcp
from .patch_replay import OUT,OpenArmFeed,reference,score

# Spatial sampling scale from the local pinhole camera, not an execution tolerance.
def project(points,obs):
    T=np.asarray(obs.view.source['T_base_camera'])
    xyz=(points-T[:3,3])@T[:3,:3]
    front=xyz[:,2]>0
    xyz=xyz[front]
    uv=np.rint((xyz@obs.K.T)[:,:2]/xyz[:,2:]).astype(int)
    h,w=obs.view.depth.shape
    ok=np.all((uv>=0)&(uv<[w,h]),axis=1)
    uv,z=uv[ok],xyz[ok,2]
    indices=np.unique(uv[:,1]*w+uv[:,0],return_inverse=True)
    y,x=np.divmod(indices[0],w)
    expected=np.full(len(x),np.inf)
    np.minimum.at(expected,indices[1].reshape(-1),z)
    valid=obs.view.valid[y,x]
    residual=obs.view.depth[y,x]-expected
    scale=expected/min(obs.K[0,0],obs.K[1,1])
    match=valid & (np.abs(residual)<=scale)
    rgb=obs.rgb[y[match],x[match]].astype(float)
    s=float(np.median(rgb[:,0]-rgb[:,2])) if len(rgb) else None
    return dict(expected=len(points),projected=len(x),covered=int(match.sum()),
                nearer=int((valid & (residual < -scale)).sum()),
                farther=int((valid & (residual > scale)).sum()),signed=s,
                sufficient=bool(match.sum()>len(points)/2))

def measure(root,old):
    job=OUT.parent/'M01-R06PATCH1'/'professional-service'
    reply=json.loads((job/(old['request']+'.response.json')).read_bytes())
    assert reply['client_request_id']==old['request']
    stream=list(map(json.loads,(root/'stream.jsonl').read_bytes().splitlines()))
    folder,=(root/'motion-reviews').iterdir()
    cutoff=json.loads((folder/'return.json').read_bytes())['returned_ns']
    stream=[e for e in stream if e['published_ns']<=cutoff]
    feed=OpenArmFeed(root,stream[0]['reference'],['d415'],lambda *a,**kw:None)
    samples=[]
    for baseline,e in zip(old['samples'],stream,strict=True):
        assert (e['evidence'],e['revision'],e['time_s'])==(baseline['evidence'],baseline['revision'],baseline['t'])
        feed.add(e)
        _,obs=feed._verified(e['revision'])
        if not samples:
            def predict(view,queries):
                assert reply['source']['snapshot_id']==e['state_id'] and queries==[reply['description']]
                with np.load(io.BytesIO(base64.b64decode(reply['probability_npz_base64']))) as a:
                    p=a['probability']
                assert sha256(p.astype('<f4').tobytes()).hexdigest()==reply['probability_array_sha256']
                return [(p,reply)]
            mask,_,seg=reference(obs,predict)
            assert seg.identity==old['region_query'] and seg.source_binding==old['binding']
            points=obs.view.xyz[mask]
            anchor=None
        static=project(points,obs)
        contacts=obs.body['finger_contacts']
        both=contacts.get('left') is True and contacts.get('right') is True
        if not both:anchor=None
        if both and anchor is None and static['sufficient']:
            anchor=tcp(obs)
        rigid=None
        if anchor is not None:
            T=tcp(obs)@np.linalg.inv(anchor)
            rigid=project(points@T[:3,:3].T+T[:3,3],obs)
        choices=[x['signed']>0 for x in (static,rigid) if x and x['sufficient']]
        label=choices[0] if len(set(choices))==1 else None
        samples.append(dict(t=e['time_s'],revision=e['revision'],state=e['state_id'],both=both,
                            static=static,rigid=rigid,appearance=label,identity=None))
    return samples

def main():
    # Freeze every observation-only output before opening render events.
    results=[]
    t=time.monotonic()
    for i in range(1,6):
        root=Path('runs')/(OUT.parent/f'M05-R06REV{i}'/'run').read_text().strip()
        old=json.loads((OUT.parent/'M01-R06PATCH1'/f'trace{i}.json').read_bytes())
        assert old['run']==root.name
        rows=measure(root,old)
        (OUT/f'case{i}.json').write_text(json.dumps(rows,indent=2,allow_nan=False))
        results.append((root,old,rows))
    seconds=time.monotonic()-t
    scores=[]
    for root,old,rows in results:
        baseline=score(old,map(json.loads,(root/'activity.jsonl').read_bytes().splitlines()))
        def counts(group):
            return {name:sum(r['appearance'] is val for r in rows if (r['t'] in baseline['truth'])==group)
                    for name,val in [('red',True),('not_red',False),('unknown',None)]}
        result=dict(run=root.name,changed=counts(True),unchanged=counts(False),
                    original_false=len(baseline['false_alarm']),original_miss=len(baseline['missed']),
                    first_red=next((r['t'] for r in rows if r['appearance']),None))
        scores.append(result)
        print(result,flush=True)
    (OUT/'result.json').write_text(json.dumps(dict(scores=scores,seconds=seconds),indent=2))
if __name__=='__main__':main()
