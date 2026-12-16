"""Zero-integration render of an optical-only marker and sight screen."""
from pathlib import Path
import json
import numpy as np
import mujoco as mj
from PIL import Image

ROOT=Path('../../R01/v2')
BASE=Path('../../R01/first')
RUN={'A':'b0295acfd0144188920637d9db2df539','B':'5627a8dca80e4249b0f0f1873cca9b61'}
COLORS={'red':[1,0,0,1],'blue':[0,0,1,1]}

def decorate(scene,center,color,screen):
    scene.flags[mj.mjtRndFlag.mjRND_REFLECTION]=0
    def box(xyz,size,rgba):
        g=scene.geoms[scene.ngeom]
        mj.mjv_initGeom(g,mj.mjtGeom.mjGEOM_BOX,np.array(size,float),np.array(xyz,float),
                        np.eye(3).ravel(),np.array(rgba,np.float32))
        scene.ngeom+=1
    box(center+[0,0,.011],[.015,.015,.001],COLORS[color])
    if screen:
        box(center+[.045,0,.032],[.002,.034,.032],[.85,.85,.85,1])

if __name__=='__main__':
    model=mj.MjModel.from_xml_path(str(BASE/'compiled-input.xml'))
    camera=model.camera('agentview')
    far=json.loads((BASE/'cameras.json').read_text())['far']
    camera.pos[:]=far['pos']
    camera.quat[:]=far['quat']
    camera.fovy[:]=far['fovy']
    opt=mj.MjvOption()
    opt.geomgroup[0]=0
    opt.sitegroup[:]=0
    d=mj.MjData(model)
    with mj.Renderer(model,height=384,width=384) as renderer:
        for label,key,index in [('start','B',9),('A','A',42),('B','B',54)]:
            path=Path('runs')/RUN[key]/'evaluation/trace.jsonl'
            x=json.loads(path.read_text().splitlines()[index])['state']
            d.qpos[:]=x[1:1+model.nq]
            d.qvel[:]=x[1+model.nq:]
            mj.mj_forward(model,d)
            for cam in ('agentview','robot0_eye_in_hand'):
                for screen in (True,False):
                    pair=[]
                    for color in COLORS:
                        renderer.update_scene(d,camera=cam,scene_option=opt)
                        decorate(renderer.scene,np.array([.15148,.02973,.00892]),color,screen)
                        image=renderer.render().copy()
                        pair.append(image)
                        Image.fromarray(image).save(ROOT/f'{label}-{cam}-{int(screen)}-{color}.png')
                    print(label,cam,screen,np.any(pair[0]!=pair[1],axis=2).sum())
