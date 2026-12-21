import re,json,hashlib,gzip

def archive(p):
    read=lambda n:json.loads((p/n).read_bytes())
    sha=lambda b:hashlib.sha256(b).hexdigest()
    files=read('files.json')
    count=sum(f.endswith('.wire') for f in files)
    def wire(i):
        def replace(m):return (p.parent/(m[1].decode()+'.b64')).read_bytes()
        raw=re.sub(rb'@R02PNG([0-9a-f]{64})@',replace,(p/f'{i}.wire.refs').read_bytes())
        assert sha(raw)==files[f'{i}.wire']
        assert sha((p/f'{i}.response').read_bytes())==files[f'{i}.response']
        return json.loads(raw)
    def data(n):
        raw=gzip.decompress((p/(n+'.gz')).read_bytes())
        assert sha(raw)==files['evaluation/'+n]
        return list(map(json.loads,raw.splitlines()))
    return files,count,wire,data
