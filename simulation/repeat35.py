"""Repeat literal payloads, no tools. Fixed order alternates the direction."""
import live35,json,sys,hashlib
from harness01.context import invoke
from agent import local,put
from pathlib import Path
def read(f):return json.loads(f.read_text())
source=Path('../../fork')
dest=Path('../../repeat')
names=['CPU3','CGU3','CPK3','CGJ7']
for j in range(2):
 for n in (names if not j else names[::-1]):
    for arm in (['CR','CP'] if (j+names.index(n))%2==0 else ['CP','CR']):
        a=source/n/arm
        file,=a.glob('*.wire')
        d=dest/n/arm/str(j);d.mkdir(parents=True)
        wire=read(file)
        r=invoke(wire,d,local)
        assert (d/file.name).read_bytes()==file.read_bytes()
        put(d/'output.json',r)
        print(n,arm,j,r.get('usage',{}).get('total_tokens'),flush=True)
