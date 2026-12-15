"""Build scratch-only fixed-branch controls on E1, reusing all execution guards."""
from pathlib import Path
assert Path.cwd().parent.name=='v19e'
s=Path('budget19e.py').read_text()
s=s.replace("p=R/read(R/'DD18f/P8/run.json')['run']",'''import cv2
from openarm_mcp.segment import segment
from viewpoint10 import MetricView
key,phase,variant,rank=sys.argv[2:]
retry=phase=='retry'
p=R/read(R/('DD18f' if retry else 'QA18f')/key/'run.json')['run']''').replace("assert len(old)==11","assert not retry or len(old)==11").replace("inst=Higher(sys.argv[1],'P8')","inst=Higher(sys.argv[1],key)")
a=s.index("    if name=='locate_object'")
b=s.index('    z=inst.call')
block=s[s.index('        def ask'):s.index('        row=ask')]
place=s[s.index('        if row["preview"]'):s.index('    if i==10 and sys.argv[2]=="alternate"')].replace('if result["status"]','if retry and result["status"]')
place=place.replace('["options"][0]','["options"][int(rank)]')
new='''    if i==(10 if retry else 1):
'''+block+'''        box=[190,450,310,560] if retry else a['box']
        query='chocolate pudding'
        src=R/read(R/'FF18f'/key/'run.json')['run']
        orig=read(src/'events.json')['calls'][9 if retry else 1]['result']['id']
        rev=read(src/(orig+'.json'))['source']['revision']
        assert (src/(rev+'.png')).read_bytes()==(s.run/(s.snap+'agentview.png')).read_bytes()
        def locate(v,description,rect,prediction=None):
            x,y,a,b=np.array(rect)*384/1000
            pad=7
            if variant=='center':
                x,y,a,b=(3*x+a)/4,(3*y+b)/4,(x+3*a)/4,(y+3*b)/4
                pad=3
            roi=tuple(map(int,np.clip(np.rint([x,y,a,b])+[-pad,-pad,pad,pad],1,383)))
            cv2.setRNGSeed(0)
            meta,items=segment(v,description,roi)
            if not items:raise ValueError('empty_segmentation')
            mask,region=items[0]
            return dict(source=v.source,query=description,segmentation=meta,region=region,geometry=v.geometry(mask)),mask
        prior=MetricView.locate
        MetricView.locate=locate
        try:row=ask("locate_object",camera="agentview",query=query,snapshot_id=s.snap,box=box)
        finally:MetricView.locate=prior
        name='execute_grasp_attempt'
'''+place
s=s[:a]+new+s[a:s.index('    if i==10 and sys.argv[2]')]+s[b:]
s=s.replace("R/'QA18f/P8/run.json'","R/'QA18f'/key/'run.json'").replace('step=96','step=96 if retry else 10')
s=s[:s.index('n=168')] + '''n=168 if retry else 10
assert (s.run/t).read_bytes().splitlines()[:n]==before.splitlines()[:n]
print('matched',n)
'''
Path('branch20.py').write_text(s)
