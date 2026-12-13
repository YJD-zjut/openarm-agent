"""Simulation-only subprocess. Narrow wire format, no state, reward or label export."""
import json, sys
from pathlib import Path
import numpy as np


def main(folder):
    from libero.libero import get_libero_path
    from libero.libero.envs import OffScreenRenderEnv
    from robosuite.utils import camera_utils as cu

    f = next(
        (Path(get_libero_path("bddl_files")) / "libero_spatial").glob(
            "*from_table_center*"
        )
    )
    env = OffScreenRenderEnv(
        bddl_file_name=str(f), camera_heights=256, camera_widths=256, camera_depths=True
    )
    try:
        env.seed(101)
        ob = env.reset()
        for i, line in enumerate(sys.stdin):
            a = json.loads(line)
            if a is not None:
                u = np.asarray(a, float)
                if u.shape != (3,) or not np.all(np.abs(u) <= 0.15):
                    raise ValueError("command bounds")
                for _ in range(4):
                    ob, _, _, _ = env.step(np.r_[u, 0.0, 0.0, 0.0, 0.0])
            data = dict(eef=ob["robot0_eef_pos"], time=env.sim.data.time)
            for name in ["agentview", "robot0_eye_in_hand"]:
                data[name] = ob[name + "_image"][::-1]
                data[name + "_z"] = cu.get_real_depth_map(
                    env.sim, ob[name + "_depth"][::-1].squeeze()
                )
                data[name + "_T"] = cu.get_camera_extrinsic_matrix(env.sim, name)
                data[name + "_K"] = cu.get_camera_intrinsic_matrix(
                    env.sim, name, 256, 256
                )
            np.savez_compressed(folder / f"{i}.npz", **data)
            print("READY", i, flush=True)
    finally:
        env.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
