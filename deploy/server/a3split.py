import json,hashlib,sys
from pathlib import Path
def split():
    root=Path(__file__).resolve().parent/'fixturesA3'
    groups={'collect':[],'eval':[]}
    seen=set()
    for i in range(16):
        pair=[]
        for j in (i%2,1-i%2):
            p=root/str(2040+2*i+j)
            a=json.loads((p/'source.json').read_text())
            assert a['valid'] and int(a['case'][1:])==40+2*i+j
            group='collect' if a['index'] in (0,4,22,28) else 'eval'
            groups[group].append(a['case'])
            pair.append(hashlib.sha256((p/'states.npy').read_bytes()).hexdigest())
        assert pair[0]==pair[1] and pair[0] not in seen
        seen.add(pair[0])
    assert all(len(v)==16 for v in groups.values())
    return groups
if __name__=='__main__':print(' '.join(split()[sys.argv[1]]))
