"""Optional alternative, never actuates or overrides the original candidate."""
import base64,json,time
from agent import local

def alternative(s,oid,task):
    row=json.loads((s.run/(oid+'.json')).read_text())
    cam='robot0_eye_in_hand' if row['source']['camera']=='agentview' else 'agentview'
    url='data:image/png;base64,'+base64.b64encode((s.run/(s.snap+cam+'.png')).read_bytes()).decode()
    text='Task: '+task+' Locate the object to be picked up in this camera image. Use 0..1000 image coordinates. Return only a tight JSON array [xmin,ymin,xmax,ymax] or [] if not visible.'
    d=dict(model='qwen4',messages=[dict(role='user',content=[dict(type='image_url',image_url=dict(url=url)),dict(type='text',text=text)])],temperature=0,max_tokens=1536,reasoning_effort='low')
    (s.run/'alt.request.json').write_text(json.dumps(d))
    t=time.monotonic()
    r=local(d)
    (s.run/'alt.response.json').write_text(json.dumps(dict(elapsed=time.monotonic()-t,response=r,oid=oid)))
    out=dict(camera=cam,fallible=True)
    try:
        b=json.loads(r['choices'][0]['message']['content'] or 'null')
        if not isinstance(b,list) or len(b)!=4 or not all(type(x)==int and 0<=x<=1000 for x in b) or b[0]>=b[2] or b[1]>=b[3]:
            return dict(out,status='not_localized')
        out['box']=b
        out['location']=s.measure(cam,row['query'],b,s.snap)
        out['preview']=s.preview(out['location']['id'])
    except (ValueError,TypeError) as exc:
        out['failure']=str(exc)
    return out
