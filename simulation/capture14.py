"""Isolated LIBERO scene factory. Only RGB is consumed by decisions."""
import numpy as np, json, sys
from pathlib import Path
from scipy.spatial.transform import Rotation
from libero.libero import get_libero_path
from libero.libero.envs import OffScreenRenderEnv
from PIL import Image


def scene(folder, seed, swap, names=("alphabet_soup", "tomato_sauce"), offset=0):
    folder.mkdir(parents=True)
    regs = []
    for i, y in enumerate([-0.115, 0.115, 0.32]):
        x = 0 if i < 2 else -0.17
        regs.append(
            f"(r{i} (:target floor) (:ranges (({x-.022} {y-.022} {x+.022} {y+.022}))))"
        )
    b = folder / "task.bddl"
    b.write_text(
        f"""(define (problem LIBERO_Floor_Manipulation)
 (:domain robosuite)
 (:language Inspect the cans)
 (:regions {' '.join(regs)} (contain_region (:target basket_1)))
 (:fixtures floor - floor)
 (:objects alphabet_soup_1 - alphabet_soup tomato_sauce_1 - tomato_sauce basket_1 - basket)
 (:obj_of_interest alphabet_soup_1 basket_1)
 (:init (On alphabet_soup_1 floor_r{swap}) (On tomato_sauce_1 floor_r{1-swap}) (On basket_1 floor_r2))
 (:goal (And (In alphabet_soup_1 basket_1_contain_region)))
 )"""
    )
    if names != ("alphabet_soup", "tomato_sauce"):
        b.write_text(
            b.read_text()
            .replace("alphabet_soup", names[0])
            .replace("tomato_sauce", names[1])
            .replace("cans", "objects")
        )
    env = OffScreenRenderEnv(
        hard_reset=False,
        bddl_file_name=str(b),
        camera_heights=384,
        camera_widths=384,
        camera_depths=True,
    )
    try:
        env.seed(seed)
        env.reset()
        # Modify only initial yaw, before any rollout, composing in world axes
        for name in [k + "_1" for k in names]:
            joint = env.env.objects_dict[name].joints[-1]
            pose = env.sim.data.get_joint_qpos(joint).copy()
            r = Rotation.from_euler(
                "z", seed % 8 * 45 + offset, degrees=True
            ) * Rotation.from_quat(np.roll(pose[3:], -1))
            pose[3:] = np.roll(r.as_quat(), 1)
            env.sim.data.set_joint_qpos(joint, pose)
        env.sim.forward()
        states = [env.get_sim_state()]
        for _ in range(10):
            env.step(np.r_[np.zeros(6), -1.0])
            states.append(env.get_sim_state())
        sim = env.sim
        idx = sim.model.camera_name2id("agentview")
        cams = {}
        for name, p in [
            ("far", [0.85, 0, 0.65]),
            ("close", [0.46, 0, 0.13]),
            ("side", [0.36, 0.28, 0.145]),
        ]:
            z = np.asarray(p) - [0, 0, 0.04]
            z /= np.linalg.norm(z)
            x = np.cross([0, 0, 1], z)
            x /= np.linalg.norm(x)
            q = np.roll(
                Rotation.from_matrix(np.column_stack((x, np.cross(z, x), z))).as_quat(),
                1,
            )
            sim.model.cam_pos[idx] = p
            sim.model.cam_quat[idx] = q
            sim.model.cam_fovy[idx] = 48
            sim.forward()
            rgb, depth = sim.render(
                camera_name="agentview", width=384, height=384, depth=True
            )
            Image.fromarray(rgb[::-1]).save(folder / (name + ".png"))
            cams[name] = dict(pos=p, quat=q.tolist(), fovy=48)
            np.save(folder / (name + ".npy"), depth[::-1])
        (folder / "cameras.json").write_text(json.dumps(cams))
        xyz = {
            k: sim.data.body_xpos[i].tolist() for k, i in env.env.obj_body_id.items()
        }
        (folder / "oracle.json").write_text(
            json.dumps(
                dict(
                    seed=seed,
                    swap=swap,
                    xyz=xyz,
                    quat={
                        k: sim.data.body_xquat[i].tolist()
                        for k, i in env.env.obj_body_id.items()
                    },
                )
            )
        )
        np.save(folder / "states.npy", states)
    finally:
        env.close()


if __name__ == "__main__":
    root = Path("runs") / sys.argv[1]
    root.mkdir()
    for j, seed in enumerate(map(int, sys.argv[2:])):
        for swap in (0, 1):
            scene(root / str(j * 2 + swap), seed, swap)
