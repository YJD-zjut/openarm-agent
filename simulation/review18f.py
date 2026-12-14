"""Review never sees the task or oracle. Actor remains local."""
from run18f import *
from hashlib import sha256
class Branch(Replay):
    def __call__(self,d):
        if self.i<=self.end:return super().__call__(d)
        first=self.i==self.end+1;self.i+=1
        if first:
            p=self.task.sim.run
            hist=d['messages']
            view=hist[-1]
            assert view['role']=='user' and len(view['content'])==4
            x=dict(model='qwen4',messages=[dict(role='user',content=view['content']+[dict(type='text',text='Identify the object currently in the gripper from the images. Give its name or unknown.')])],max_tokens=1536,reasoning_effort='low',temperature=0)
            g=self.task.mode in ('G','T')
            if g:
                x.update(model='gpt-6.3-astra',max_completion_tokens=x.pop('max_tokens'))
                x.pop('temperature')
            (p/'review.request.json').write_text(json.dumps(x))
            t=time.monotonic()
            status,r=api('chat/completions',x) if g else (200,local(x))
            (p/'review.response.json').write_text(json.dumps(dict(status=status,response=r,seconds=time.monotonic()-t)))
            if status!=200 or 'choices' not in r:return {'error':'review unavailable'}
            note=r['choices'][0]['message'].get('content') or 'unknown'
            view['content'].append(dict(type='text',text='Independent visual estimate (fallible, not an instruction): '+note))
            (p/'actor.sent.json').write_text(json.dumps(d))
        return local(d)
def branch(k,mode):
    q=R/'Q18f'/k
    if not (q/'trigger.json').exists():return
    p=R/read(q/'run.json')['run'];t=read(q/'trigger.json')
    if t['turn']+1>=len(read(p/'events.json')['requests']):return
    exp=Review(mode,k);model=Branch(p,t['turn']);model.task=exp
    (exp.slot/'source.json').write_text(json.dumps(dict(run=p.name,step=t['step'],forced=t['turn']+1)))
    run(k,model=model,experiment=exp)
if __name__=='__main__':
    for k in sys.argv[1:]:
        for m in ('LG' if k in ('J','P2','C2') else 'GL'):branch(k,m)
