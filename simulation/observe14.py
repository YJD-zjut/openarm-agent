"""Renderer only. Never exports names, actor or evaluation fields into policy payloads."""
from pathlib import Path
import json, numpy as np
from PIL import Image
from libero.libero.envs import OffScreenRenderEnv

root = Path("runs")
dest = root / "windows14"
dest.mkdir()
for i in range(8):
    f = root / "cross14" / str(i)
    env = OffScreenRenderEnv(
        bddl_file_name=str(f / "task.bddl"),
        camera_heights=384,
        camera_widths=384,
        camera_depths=True,
    )
    try:
        env.seed(101)
        env.reset()
        cam = json.loads((f / "cameras.json").read_text())["far"]
        for l in (root / "branches14.jsonl").read_text().splitlines():
            r = json.loads(l)
            if r["scene"] != i:
                continue
            traces = (
                (root / r["run"] / "evaluation/trace.jsonl").read_text().splitlines()
            )
            for label, line in [("before", traces[9]), ("after", traces[-1])]:
                env.set_init_state(np.asarray(json.loads(line)["state"]))
                s = env.sim
                ix = s.model.camera_name2id("agentview")
                s.model.cam_pos[ix] = cam["pos"]
                s.model.cam_quat[ix] = cam["quat"]
                s.model.cam_fovy[ix] = cam["fovy"]
                s.forward()
                img = s.render(camera_name="agentview", height=384, width=384)[::-1]
                Image.fromarray(img).save(dest / f"{i}{r['choice']}-{label}.png")
    finally:
        env.close()
