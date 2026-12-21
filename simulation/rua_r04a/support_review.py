"""Do not use the scientist's grading function. Separate motion and support histories."""
from pathlib import Path
from rua_r04a.panda_files import archive
import hashlib,json,gzip,sys
root=Path(sys.argv[1])
for i in range(141,147):
    p=root/f'R04S{i}'
    files,n,wire,data=archive(p)
    def verified(name):
        raw=(p/name).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==files[name]
        return raw
    trace=verified('evaluation/trace.jsonl').splitlines()
    if i==141:prefix=trace[:90]
    if i not in (143,144):assert prefix==trace[:90]
    loads=list(map(json.loads,gzip.decompress(verified('evaluation/loads.jsonl.gz')).splitlines()))
    rows=data('a11.jsonl')
    terms=[r for r in rows if r['terminal']]
    assert len(loads)==len(trace)*25
    base=terms[0]['objects']['19']['xyz'][0]
    print(i,'steps',len(trace),'final_dx_mm',1000*(terms[-1]['objects']['19']['xyz'][0]-base))
    for segment,r in zip(data('boundary.jsonl'),terms,strict=True):
        k=segment['end']
        if i not in (143,144) and k<=90:continue
        obj=r['objects']['19']
        subset=loads[25*segment['start']:25*k]
        assert abs(subset[-1]['post_s']-r['time'])<1e-8
        def vertical(row,role):
            return sum(c['force_N'][2] for c in row['contacts'] if c['role']==role)
        fingers=sorted({g for g,b,ok in r['fingers'] if b==19 and ok})
        print(k,r['action'],segment['error'],fingers,obj['links'],round(1000*obj['clearance'],4),
            'last hand/table, peak table',*[round(v,4) for v in (vertical(subset[-1],'hand'),
                    vertical(subset[-1],'table'),max(vertical(x,'table') for x in subset))])
