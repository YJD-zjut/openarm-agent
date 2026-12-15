"""Offline acceptance. No agent or model calls. Reference data stays evaluator-only."""
import json
import sys
import hashlib
from pathlib import Path

import numpy as np
from PIL import Image
from egl import check, require

WS = Path.cwd().parents[1]
sys.path.insert(0, str(Path.cwd()))


def camera(name, rgb, depth, size):
    from egl import check_display
    check_display()
    from OpenGL.GL import glGetString, GL_RENDERER, GL_VENDOR
    vendor = glGetString(GL_VENDOR)
    require(vendor and b"NVIDIA" in vendor, "non-NVIDIA context")
    require(rgb.shape == (*size, 3) and rgb.dtype == np.uint8 and rgb.std() > 0, name)
    require(depth.shape == size and np.isfinite(depth).all() and (depth > 0).any(), name)
    output = Path(sys.argv[2])
    Image.fromarray(rgb).save(output / (name + ".png"))
    np.save(output / (name + "_m.npy"), depth)
    print(name, glGetString(GL_RENDERER), rgb.shape, float(rgb.std()), float(depth.max()),
          hashlib.sha256(rgb.tobytes()).hexdigest(), flush=True)


def openarm():
    import cv2, ompl.base, ompl.geometric, backend, run18f
    from model import make, mj
    from vision import capture
    m = make({})
    d = mj.MjData(m)
    mj.mj_forward(m, d)
    with mj.Renderer(m, height=480, width=640) as renderer:
        for name in ("d415", "d435"):
            rgb, z, T = capture(m, d, renderer, name)
            require(np.isfinite(T).all(), name)
            camera(name, rgb, z, (480, 640))
    mj.mj_step(m, d)
    require(np.isfinite(d.qpos).all() and d.time > 0, "OpenArm dynamics")
    print("OpenArm", mj.__version__, m.nq, d.time)


def panda(number, replay):
    from libero.libero.envs import OffScreenRenderEnv
    from robosuite.utils.camera_utils import get_real_depth_map
    p = Path("runs/cross14") / str(number)
    env = OffScreenRenderEnv(bddl_file_name=str((p/"task.bddl").resolve()),
                             camera_heights=384, camera_widths=384, camera_depths=True)
    try:
        env.seed(101)
        env.reset()
        env.set_init_state(np.load(p/"states.npy", allow_pickle=False)[0])
        cam = json.loads((p/"cameras.json").read_text())["far"]
        m = env.sim.model
        j = m.camera_name2id("agentview")
        m.cam_pos[j], m.cam_quat[j], m.cam_fovy[j] = cam["pos"], cam["quat"], cam["fovy"]
        env.sim.forward()
        ref = [json.loads(s) for s in (WS/"reference/P.jsonl").read_text().splitlines()]
        require(len(ref) == 227 and (not replay or number == 1810), "reference")
        peak, flips = 0., []
        import replay_trace
        rows = []
        for i in range(227 if replay else 10):
            u = np.r_[np.zeros(6), -1.] if i < 10 else np.asarray(ref[i]["u"])
            ob, _, _, _ = env.step(u)
            state = env.get_sim_state()
            require(np.isfinite(state).all(), "dynamics")
            if number == 1810:
                require(np.array_equal(u, ref[i]["u"]), "control mismatch")
                peak = max(peak, float(np.max(np.abs(state - np.asarray(ref[i]["state"])))))
                rows.append(replay_trace.sample(env.sim,state,ref[i],i,env.check_success()))
                if rows[-1]["success"] != ref[i]["success"]:
                    flips.append(i+1)
            if i == 9 or (replay and i == 226):
                for n in ("agentview", "robot0_eye_in_hand"):
                    z = get_real_depth_map(env.sim, ob[n+"_depth"][::-1].squeeze())
                    camera(f"{number}_{i+1}_{n}", ob[n+"_image"][::-1], z, (384, 384))
        if number == 1810:
            replay_trace.save(Path(sys.argv[2]),m._model,rows)
            print("P steps", i+1, "max_abs_state_delta", peak, "predicate_mismatch_steps", flips)
            require(peak <= 1e-6 and not flips, "historical replay divergence")
    finally:
        env.close()


if __name__ == "__main__":
    check()
    if sys.argv[1] == "openarm":
        openarm()
    elif sys.argv[1] == "replay":
        panda(1810, True)
    else:
        n = int(sys.argv[1])
        require(1810 <= n <= 1815, n)
        panda(n, False)
