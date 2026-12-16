"""Optical RGB only, from a separate render copy of the current state."""
import json
import numpy as np
import mujoco as mj
from r01_v2_scene import BASE, decorate


def render(state, color, screen):
    model=mj.MjModel.from_xml_path(str(BASE/'compiled-input.xml'))
    camera=model.camera('agentview')
    far=json.loads((BASE/'cameras.json').read_text())['far']
    camera.pos[:]=far['pos']
    camera.quat[:]=far['quat']
    camera.fovy[:]=far['fovy']
    opt=mj.MjvOption()
    opt.geomgroup[0]=0
    opt.sitegroup[:]=0
    data=mj.MjData(model)
    data.qpos[:]=state[1:1+model.nq]
    data.qvel[:]=state[1+model.nq:]
    mj.mj_forward(model,data)
    frames={}
    with mj.Renderer(model,height=384,width=384) as renderer:
        for cam in ('agentview','robot0_eye_in_hand'):
            renderer.update_scene(data,camera=cam,scene_option=opt)
            decorate(renderer.scene,np.array([.15148,.02973,.00892]),color,screen)
            frames[cam]=renderer.render().copy()
    return frames
