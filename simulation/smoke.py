from model import *

m = make({})
d = mj.MjData(m)
for i in range(m.njnt):
    print(i, m.joint(i).name, m.jnt_range[i])
d.qpos[:18] = [0, 0, 0, 1.57, 0, 0, 0, 0.044, 0.044] * 2
d.ctrl[:] = d.qpos[np.r_[0:8, 9:17]]
mj.mj_forward(m, d)
print(
    "start", [(m.geom(c.geom1).name, m.geom(c.geom2).name, c.dist) for c in d.contact]
)
mj.mj_step(m, d, nstep=1000)
print(
    "end",
    d.qpos,
    [(m.geom(c.geom1).name, m.geom(c.geom2).name, c.dist) for c in d.contact][:8],
)
with mj.Renderer(m, 480, 640) as r:
    from PIL import Image

    for n in K:
        r.update_scene(d, camera=n)
        Image.fromarray(r.render()).save("/tmp/" + n + ".png")
