"""Read an optional, locally authorized E4 encoder-FK reference."""
import sys
from model import *

s = read(sys.argv[1])
for name, m in [
    ("upstream", mj.MjModel.from_xml_path(str(ASSETS / "pedestal/bimanual.xml"))),
    ("lab_definition", make({})),
]:
    d = mj.MjData(m)
    d.qpos[9:16] = s["q"]
    mj.mj_forward(m, d)
    b = d.body("openarm_right_hand_tcp")
    D = np.linalg.inv(np.array(s["T"])) @ pose(b.xpos, b.xmat.reshape(3, 3))
    print(
        name,
        "m rad",
        np.linalg.norm(D[:3, 3]),
        Rotation.from_matrix(D[:3, :3]).magnitude(),
    )
    if name == "lab_definition":
        assert np.allclose(D, np.eye(4), atol=1e-8)
