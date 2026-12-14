"""Diagnostic after observation of a failure. Same query and images, no labels."""
from paired18d import *
from agent import local
def main(mode):
    root=Path('../../v18f/blind')/mode
    root.mkdir(parents=True)
    for group in ["P2","P"]:
        r=Path('runs')
        p=r/load(r/"Q18f"/group/"run.json")['run']
        snap=load(r/'Q18f'/group/'trigger.json')['turn']
        history=load(p/'history.json')
        nth=[i for i,m in enumerate(history) if m['role']=='assistant'][snap]
        last=next(m for m in history[nth+1:] if m['role']=='user')
        assert last['role']=='user' and len(last['content'])==4
        for kind in ['open','task']:
            query=('Identify the object currently in the gripper from the images. Give its name or unknown.' if kind=='open' else 'Based on the images, is the object currently in the gripper chocolate pudding? Answer yes, no, or unknown.')
            d=dict(model='qwen4',messages=[dict(role='user',content=last['content']+[dict(type='text',text=query)])],reasoning_effort='low',max_tokens=1536,temperature=0)
            if mode=='cloud':
                d.update(model='gpt-6.3-astra',max_completion_tokens=d.pop('max_tokens'))
                d.pop('temperature')
            base=group+'_'+kind
            (root/(base+'.request.json')).write_text(json.dumps(d))
            t=time.monotonic()
            status,y=api('chat/completions',d) if mode=='cloud' else (200,local(d))
            (root/(base+'.response.json')).write_text(json.dumps(dict(seconds=time.monotonic()-t,status=status,response=y)))
            print(base,str(y.get('choices',[{'message':{}}])[0]['message'].get('content'))[:145],flush=True)
if __name__=='__main__':main(sys.argv[1])
