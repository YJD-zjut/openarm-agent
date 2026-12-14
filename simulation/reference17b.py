from natural17b import *
import base64
class Reference(PandaTask):
    def begin(self,s,h,e):
        ans=json.loads(Path('runs/pilot17/1700near.response.json').read_text())['choices'][0]['message']['content'].strip()
        assert ans in ('L','R')
        b=base64.b64encode(Path('runs/cross14/1700/close.png').read_bytes()).decode()
        h[1]['content']=[dict(type='image_url',image_url=dict(url='data:image/png;base64,'+b)),dict(type='text',text=f'Historical reference only, not the current scene. Previous visual hypothesis for alphabet soup: {"left" if ans=="L" else "right"} can in this reference image. Unverified. Current layout is independent. Task: '+h[1]['content'])]
        return h
if __name__=='__main__':
    schedule=[('ref',31),('pair',12),('ref',12),('ref',41),('pair',41)]
    for name in ['ref','pair']:
        root=Path('runs/'+name+'17b')
        root.mkdir()
        (root/'version.json').write_text(json.dumps(dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),schedule=schedule)))
    assert digest(V/'C.npy')==json.loads(Path('runs/base17b/version.json').read_text())['manifest']['C']['sha']
    for name,i in schedule:
        root=Path('runs/'+name+'17b')
        key='C'+str(i)
        text=TASKS['C'].split('/')[1].replace('_',' ')+'. Release, withdraw and verify the result.'
        typ=Reference if name=='ref' else PandaTask
        st=time.monotonic()
        try:run(key,experiment=typ(root,key,dict(initial=i,suite12='C'),text,None))
        except Exception:
            (root/(key+'.failure')).write_text(traceback.format_exc())
            traceback.print_exc()
        with (root/'cost.jsonl').open('a') as f:
            print(json.dumps(dict(case=key,elapsed=time.monotonic()-st)),file=f)
