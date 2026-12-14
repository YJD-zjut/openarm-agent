"""Matched next decision on exact first post-placement requests. Tools not executed."""
from track18j import frames,read,Path,json
from agent import local
import time
out=Path('../../v18j/next');out.mkdir()
for i,(k,g) in enumerate([('J4','JB'),('J4','JC'),('J5','JC'),('J5','JB')]):
    p=Path('runs')/read(Path('runs')/(g+'18f')/k/'run.json')['run']
    c=next(x for x in read(p/'events.json')['calls'] if x['tool']=='place_on_support')
    assert c['result']['status']=='motion_completed'
    z=frames(p)[2]
    for mode in (['raw','delta'] if i%2==0 else ['delta','raw']):
        req=read(p/('%d.request.json'%(c['i']+1)))
        m=req['messages'][-2]
        assert m['tool_call_id']==c['id']
        if mode=='delta':
            payload=json.loads(m['content'])
            payload['support_motion_estimate']=dict(source='pre/post RGB-D alignment, world XY, grid 10 mm',meaning='match and static are geometric support fractions at best translation and zero; not a task verdict',**z)
            m['content']=json.dumps(payload,ensure_ascii=False)
        base=out/(k+g+mode)
        base.with_suffix('.request.json').write_text(json.dumps(req))
        t=time.monotonic();r=local(req)
        base.with_suffix('.response.json').write_text(json.dumps(dict(elapsed=time.monotonic()-t,response=r)))
        a=r['choices'][0]['message']
        print(k,g,mode,[x['function']['name'] for x in a.get('tool_calls',[])],str(a.get('content'))[:48],r['usage']['total_tokens'],flush=True)
