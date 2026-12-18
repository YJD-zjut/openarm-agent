"""Clean-history, no dispatch, illumination x representation x order."""
import base64,hashlib,sys,json
from pathlib import Path
import numpy as np
from backend import put
from rua_e.episode import Scene,infer
from rua_e.tasks import task


def capture(folder):
    cfg,_,_,_=task('E04','hold')
    s=Scene(cfg)
    try:
        pose=s.d.qpos.copy()
        assert s.m.nlight==1 and s.m.light_castshadow[0]
        for light in ('native','shadow_off'):
            if light=='shadow_off':
                s.m.light_castshadow[0]=False
            s.get_robot_snapshot()
            assert np.array_equal(pose,s.d.qpos)
            if light=='native':
                depths=[f[1].copy() for f in s.frames.values()]
            else:
                assert all(np.array_equal(a,b[1]) for a,b in zip(depths,s.frames.values()))
            put(folder/(light+'.json'),dict(snapshot=s.snap,run=s.run.name,
                                           t=s.d.time,surfaces=s.views['d415']))
    finally:
        s.close()


def ask(folder):
    for reverse in (False,True):
        for mode in ('pixel','rgb'):
            for light in ('native','shadow_off'):
                ref=json.loads((folder/(light+'.json')).read_text())
                s=ref['surfaces']
                ids=list(range(len(s)))
                if reverse:ids.reverse()
                options={str(i):{k:s[j][k] for k in (['uv'] if mode=='pixel' else ['uv','rgb'])}
                         for i,j in enumerate(ids)}
                msg='相机图像与可见区域见下，uv是胸部图像像素，左上为原点。绿色圆柱对应哪个编号？请只答编号，不确定答UNKNOWN。'+json.dumps(options)
                content=[dict(type='text',text=msg)]
                for cam in ['d415','d435']:
                    f=Path('runs')/ref['run']/(ref['snapshot']+cam+'.png')
                    content.extend([dict(type='text',text=cam),
                        dict(type='image_url',image_url=dict(url='data:image/png;base64,'+
                            base64.b64encode(f.read_bytes()).decode()))])
                w=dict(model='qwen4',temperature=0,reasoning_effort='low',max_tokens=512,tools=[],
                       messages=[dict(role='user',content=content)])
                stem=f'{light}-{mode}-{int(reverse)}'
                put(folder/(stem+'.request.json'),w)
                r=infer(w)
                put(folder/(stem+'.response.json'),r)
                print(stem,r.get('error'),r.get('usage'),flush=True)


if __name__=='__main__':
    dest=Path(sys.argv[1]);dest.mkdir()
    capture(dest)
    ask(dest)
