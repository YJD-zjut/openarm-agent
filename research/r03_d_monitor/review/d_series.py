"""Independent cross-stream checks directly against pinned Git blobs, from repo root."""
import gzip, json, re, subprocess, hashlib
from functools import lru_cache

REV = subprocess.check_output(['git','rev-parse','d76d2ce^{commit}'],text=True).strip()

def blob(path):
    return subprocess.check_output(['git','show',REV+':simulation/r03c_data/'+path])

def sha(x):
    return hashlib.sha256(x).hexdigest()

@lru_cache(None)
def image(key):
    return blob(key+'.b64')

def audit(case):
    def get(path):
        return blob(case+'/'+path)
    manifest = json.loads(get('files.json'))
    def check(path, raw):
        if sha(raw)!=manifest[path]:
            raise ValueError((case,path,'hash'))
        return raw
    def logs(name):
        raw=check('evaluation/'+name,gzip.decompress(get(name+'.gz')))
        return map(json.loads,raw.splitlines())
    scans=tails=0
    first=None
    step_keys=set()
    for a,b in zip(logs('a11.jsonl'),logs('pairs.jsonl'),strict=True):
        assert [a[k] for k in ('key','index','terminal','time')]==b[:4]
        assert [[p[:2],p[2:4],p[4],p[7]] for p in a['pairs']]==b[4]
        assert abs(a['time']-scans*.002)<1e-8
        if a['terminal']:
            assert a['index'][1]==26
            tails+=1
        else:
            assert a['index'][1]==scans%25+1
            k=tuple(a['key']+a['index'])
            assert k not in step_keys
            step_keys.add(k)
            scans+=1
        if a.get('error') and first is None:
            first=dict(index=a['index'],time=a['time'],error=a['error'],
                       non_table_pairs=[p[:4] for p in a['pairs'] if 1 not in p[2:4]])
    assert scans%25==0
    calls=[]; tokens=0; refs=[]; wires=[]
    for i in range(1,1+sum(k.endswith('.wire') for k in manifest)):
        raw=get(f'{i}.wire.refs')
        refs.append([h.decode() for h in re.findall(rb'@R02PNG([a-f0-9]{64})@',raw)])
        wire=re.sub(rb'@R02PNG([a-f0-9]{64})@',lambda m:image(m[1].decode()),raw)
        check(f'{i}.wire',wire)
        wires.append(sha(wire))
        d=json.loads(check(f'{i}.response',get(f'{i}.response')))
        tokens+=d['usage']['total_tokens']
        msg=d['choices'][0]['message']
        calls.extend(c['function']['name'] for c in msg.get('tool_calls') or [])
    return dict(scans=scans,tails=tails,first_error=first,requests=len(wires),tokens=tokens,
                calls=calls,final_tools=[t['function']['name'] for t in json.loads(wire).get('tools',[])],
                final_text=msg.get('content'),first_wire=wires[0],last_wire=wires[-1],
                last_images=refs[-1])

if __name__=='__main__':
    if not __debug__:raise SystemExit('assertions disabled')
    print(json.dumps(dict(version=REV,cases={c:audit(c) for c in
        ['D01','D02','D03','D04-D0','D04-D1','D04-D2']}),ensure_ascii=False,indent=2))
