"""Read-only state playback. Never use playback states for dynamics tests."""
from model import *
import time, sys


def replay(folder, export=False):
    f = Path(folder)
    m = make(read(f / "config.json"), backdrop=True)
    d = mj.MjData(m)
    a = np.load(f / "physics.npz")

    def show(i):
        d.time = a["time"][i]
        d.qpos[:] = a["qpos"][i]
        d.qvel[:] = a["qvel"][i]
        mj.mj_forward(m, d)

    camera = mj.MjvCamera()
    mj.mjv_defaultCamera(camera)
    camera.lookat[:] = [0.24, -0.05, 0.46]
    camera.azimuth = 138
    camera.elevation = -22
    camera.distance = 1.14
    if export:
        from PIL import Image

        with mj.Renderer(m, 480, 640) as r:
            for i, tag in [(0, "before"), (-1, "after")]:
                show(i)
                r.update_scene(d, camera=camera)
                Image.fromarray(r.render()).save(f / (tag + ".png"))
        return
    from mujoco import viewer

    with viewer.launch_passive(m, d, show_left_ui=False, show_right_ui=False) as ui:
        ui.cam.lookat[:] = camera.lookat
        ui.cam.distance = camera.distance
        ui.cam.azimuth = camera.azimuth
        ui.cam.elevation = camera.elevation
        while ui.is_running():
            for i in range(len(a["time"])):
                if not ui.is_running():
                    return
                show(i)
                ui.sync()
                time.sleep(0.01)


if __name__ == "__main__":
    replay(sys.argv[1], "--export" in sys.argv)
