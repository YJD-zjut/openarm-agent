"""Post hoc only. Count repeated evidence separately from new samples or stale rejections."""
import sys,json,base64,io,hashlib
from PIL import Image
from collections import Counter
from r03f_evidence import events,root
from r03g_ledger import audit

def check(tag):
    cost=audit(tag,False)
    ev=events(tag)
    path=root/tag
    sha=json.loads((path/'files.json').read_bytes())
    samples={}
    calls={}
    outcomes={}
    images={}
    for e in ev:
        if e['kind']=='sample':
            s=e['state']
            assert e['snapshot_id'] not in samples
            samples[e['snapshot_id']]=s
            images[e['snapshot_id']]=e['hashes']
        if e['kind']=='receipt':outcomes[e['call_id']]=e['result']
    delivered={}
    arrivals={e['wire']:e for e in ev if e['kind']=='delivery'}
    counts=Counter()
    motion=[]
    queries=Counter()
    for i in range(1,cost['wires']+1):
        f=str(i)+'.wire'
        w=json.loads((path/(f+'.refs')).read_bytes())
        row=arrivals.get(sha[f])
        seen={m['tool_call_id']:m['content'] for m in w['messages'] if m['role']=='tool'}
        if row and row['accepted_response']:
            assert set(row['receipt_ids'])==set(seen)
            for m in w['messages']:
                parts=m.get('content')
                if not isinstance(parts,list) or not parts:continue
                try:sid=json.loads(parts[0]['text'])['snapshot']['snapshot_id']
                except (ValueError,KeyError,TypeError):continue
                pair=[x['image_url']['url'].split(',')[1] for x in parts if x['type']=='image_url']
                if len(pair)!=2:continue
                if sid in delivered:
                    assert delivered[sid]['pair']==pair
                    continue
                for cam,k in zip(('agentview','robot0_eye_in_hand'),pair,strict=True):
                    assert k.startswith('@R02PNG') and k.endswith('@')
                    raw=(root/(k[7:-1]+'.b64')).read_bytes()
                    assert hashlib.sha256(raw).hexdigest()==k[7:-1]
                    with Image.open(io.BytesIO(base64.b64decode(raw,validate=True))) as img:
                        assert hashlib.sha256(img.tobytes()).hexdigest()==images[sid][cam]
                delivered[sid]=dict(turn=i,pair=pair)
            for cid in calls.get(i-1,[]):
                if cid not in outcomes:continue
                r=outcomes[cid]
                counts['prior_receipt_ids']+=1
                if cid not in seen:
                    counts['absent']+=1
                    continue
                content=json.loads(seen[cid])
                if 'execution' in r:
                    body=content.get('receipt',content)
                    verified={k:body.get(k)==r[k] for k in ('execution','status','steps') if k in r}
                    motion.append(dict(turn=i-1,status=r['status'],wrapped=body is not content,check=verified))
                if r.get('reason')=='stale_snapshot':
                    counts['stale']+=1
                    counts['stale_visible']+=int(content.get('reason')=='stale_snapshot')
                q=r.get('query')
                if q and 'world_m' in r and 'snapshot_id' in q:
                    snap=samples[q['snapshot_id']]
                    assert r['state_id']==snap['id'] and r['measured_sim_s']==snap['time']
                    counts['point_visible']+=int(content.get('world_m')==r['world_m'])
                    queries[(snap['id'],q['camera'],q['x'],q['y'])]+=1
        reply=path/f'{i}.response'
        if not reply.exists():continue
        a=json.loads(reply.read_bytes())
        calls[i]=[c['id'] for c in a.get('choices',[{}])[0].get('message',{}).get('tool_calls',[]) or []]
    return dict(tag=tag,samples=len(samples),states=len({s['id'] for s in samples.values()}),
                first_verified_wire=[delivered.get(k,{}).get("turn") for k in samples],
                sample_steps=[s['steps'] for s in samples.values()],unique_queries=len(queries),
                query_count=sum(queries.values()),next_accepted=dict(counts),direct_executions=motion)
if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps([check(tag) for tag in sys.argv[1:]],indent=1))
